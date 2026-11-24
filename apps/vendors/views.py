from rest_framework import generics, status, filters
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q, Count
from django.utils import timezone
from datetime import timedelta
import logging

from apps.accounts.models import Role
from apps.core.services import record_audit, create_notification
from apps.vendors.models import (
    Vendor, VendorType, VendorStatus,
    VendorContact, ContactType,
    Contract, ContractType, ContractStatus,
    VendorHistory
)
from apps.vendors.serializers import (
    VendorListSerializer,
    VendorDetailSerializer,
    VendorCreateUpdateSerializer,
    VendorContactSerializer,
    ContractSerializer,
)
from apps.vendors.permissions import CanViewVendors, CanManageVendors, CanDeleteVendors

logger = logging.getLogger('apps.vendors')


class VendorPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class VendorListView(generics.ListCreateAPIView):
    pagination_class = VendorPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'vendor_id', 'primary_contact_name', 'primary_contact_email', 'primary_contact_phone']
    ordering_fields = ['name', 'vendor_id', 'created_at']
    ordering = ['name']

    def get_permissions(self):
        if self.request.method == 'GET':
            return [CanViewVendors()]
        return [CanManageVendors()]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return VendorCreateUpdateSerializer
        return VendorListSerializer

    def get_queryset(self):
        qs = Vendor.objects.all().annotate(
            annotated_contracts=Count('contracts', distinct=True),
            annotated_assets=Count('supplied_assets', distinct=True),
            annotated_software=Count('software_licenses', distinct=True),
        )

        vendor_type = self.request.query_params.get('vendor_type')
        if vendor_type:
            qs = qs.filter(vendor_type=vendor_type)

        vendor_status = self.request.query_params.get('status')
        start_date = self.request.query_params.get('start_date') or self.request.query_params.get('date_from')
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)

        end_date = self.request.query_params.get('end_date') or self.request.query_params.get('date_to')
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)
        if vendor_status:
            qs = qs.filter(status=vendor_status)

        return qs

    def perform_create(self, serializer):
        vendor = serializer.save()
        record_audit(
            actor=self.request.user,
            action='Vendor Created',
            target_type='Vendor',
            target_id=vendor.vendor_id,
            description=f'Created vendor {vendor.name} ({vendor.vendor_id})',
        )
        VendorHistory.objects.create(
            vendor=vendor,
            action='Created',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Vendor profile created by {self.request.user.full_name}',
        )
        logger.info("Vendor created: %s (%s) by %s", vendor.name, vendor.vendor_id, self.request.user.email)


class VendorDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Vendor.objects.all()

    def get_permissions(self):
        if self.request.method == 'GET':
            return [CanViewVendors()]
        elif self.request.method == 'DELETE':
            return [CanDeleteVendors()]
        return [CanManageVendors()]

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return VendorCreateUpdateSerializer
        return VendorDetailSerializer

    def perform_update(self, serializer):
        old_status = self.get_object().status
        vendor = serializer.save()

        status_change = f" (Status changed to {vendor.status})" if old_status != vendor.status else ""
        record_audit(
            actor=self.request.user,
            action='Vendor Updated',
            target_type='Vendor',
            target_id=vendor.vendor_id,
            description=f'Updated vendor details for {vendor.name}{status_change}',
        )
        VendorHistory.objects.create(
            vendor=vendor,
            action='Updated',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Vendor profile updated{status_change}',
        )
        logger.info("Vendor updated: %s by %s", vendor.vendor_id, self.request.user.email)

    def destroy(self, request, *args, **kwargs):
        vendor = self.get_object()

        # Referential integrity protection
        has_assets = vendor.supplied_assets.exists()
        has_software = vendor.software_licenses.exists()
        has_contracts = vendor.contracts.exists()
        has_tickets = vendor.tickets.exists()

        if has_assets or has_software or has_contracts or has_tickets:
            relations = []
            if has_assets:
                relations.append(f"{vendor.supplied_assets.count()} assets")
            if has_software:
                relations.append(f"{vendor.software_licenses.count()} software licenses")
            if has_contracts:
                relations.append(f"{vendor.contracts.count()} contracts")
            if has_tickets:
                relations.append(f"{vendor.tickets.count()} tickets")

            return Response(
                {
                    "detail": f"Cannot delete vendor '{vendor.name}'. It is currently linked to {', '.join(relations)}. Set status to 'Inactive' instead."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        vendor_id = vendor.vendor_id
        vendor_name = vendor.name
        self.perform_destroy(vendor)

        record_audit(
            actor=request.user,
            action='Vendor Deleted',
            target_type='Vendor',
            target_id=vendor_id,
            description=f'Deleted unused vendor {vendor_name} ({vendor_id})',
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class VendorStatsView(APIView):
    permission_classes = [CanViewVendors]

    def get(self, request):
        today = timezone.now().date()
        soon_cutoff = today + timedelta(days=30)

        total_vendors = Vendor.objects.count()
        active_vendors = Vendor.objects.filter(status=VendorStatus.ACTIVE).count()
        active_contracts = Contract.objects.filter(status=ContractStatus.ACTIVE, end_date__gte=today).count()
        expiring_soon_contracts = Contract.objects.filter(
            status__in=[ContractStatus.ACTIVE, ContractStatus.EXPIRING_SOON],
            end_date__gte=today,
            end_date__lte=soon_cutoff,
        ).count()
        expired_contracts = Contract.objects.filter(
            Q(status=ContractStatus.EXPIRED) | Q(end_date__lt=today),
        ).exclude(status=ContractStatus.TERMINATED).count()

        return Response({
            'total_vendors': total_vendors,
            'active_vendors': active_vendors,
            'active_contracts': active_contracts,
            'expiring_soon_contracts': expiring_soon_contracts,
            'expired_contracts': expired_contracts,
        })


class VendorContactCreateView(generics.CreateAPIView):
    serializer_class = VendorContactSerializer
    permission_classes = [CanManageVendors]

    def perform_create(self, serializer):
        vendor_id = self.kwargs.get('vendor_id')
        vendor = generics.get_object_or_404(Vendor, pk=vendor_id)
        contact = serializer.save(vendor=vendor)

        record_audit(
            actor=self.request.user,
            action='Vendor Contact Added',
            target_type='Vendor',
            target_id=vendor.vendor_id,
            description=f'Added contact {contact.name} ({contact.role_title}) to {vendor.name}',
        )
        VendorHistory.objects.create(
            vendor=vendor,
            action='Contact Added',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Added {contact.contact_type} contact: {contact.name} ({contact.email})',
        )


class VendorContactDetailView(generics.DestroyAPIView):
    queryset = VendorContact.objects.all()
    serializer_class = VendorContactSerializer
    permission_classes = [CanManageVendors]

    def perform_destroy(self, instance):
        vendor = instance.vendor
        contact_name = instance.name
        instance.delete()

        record_audit(
            actor=self.request.user,
            action='Vendor Contact Removed',
            target_type='Vendor',
            target_id=vendor.vendor_id,
            description=f'Removed contact {contact_name} from {vendor.name}',
        )
        VendorHistory.objects.create(
            vendor=vendor,
            action='Contact Removed',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Removed contact {contact_name}',
        )


class ContractListView(generics.ListCreateAPIView):
    pagination_class = VendorPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'contract_id', 'vendor__name', 'notes']
    ordering_fields = ['end_date', 'start_date', 'contract_value', 'name']
    ordering = ['end_date']

    def get_permissions(self):
        if self.request.method == 'GET':
            return [CanViewVendors()]
        return [CanManageVendors()]

    def get_serializer_class(self):
        return ContractSerializer

    def get_queryset(self):
        qs = Contract.objects.select_related('vendor').all()

        vendor_id = self.request.query_params.get('vendor')
        if vendor_id:
            qs = qs.filter(vendor_id=vendor_id)

        contract_type = self.request.query_params.get('contract_type')
        if contract_type:
            qs = qs.filter(contract_type=contract_type)

        contract_status = self.request.query_params.get('status')
        if contract_status:
            qs = qs.filter(status=contract_status)

        today = timezone.now().date()
        expiring_soon = self.request.query_params.get('expiring_soon')
        if expiring_soon == 'true':
            qs = qs.filter(
                end_date__gte=today,
                end_date__lte=today + timedelta(days=30),
            ).exclude(status=ContractStatus.TERMINATED)

        expired = self.request.query_params.get('expired')
        if expired == 'true':
            qs = qs.filter(end_date__lt=today).exclude(status=ContractStatus.TERMINATED)

        return qs

    def perform_create(self, serializer):
        # Auto-generate next CTR-0001
        last = Contract.objects.order_by('-id').first()
        if last and last.contract_id and last.contract_id.startswith('CTR-'):
            try:
                seq = int(last.contract_id.split('-')[-1]) + 1
            except ValueError:
                seq = Contract.objects.count() + 1
        else:
            seq = Contract.objects.count() + 1

        contract_id = f"CTR-{str(seq).zfill(4)}"
        while Contract.objects.filter(contract_id=contract_id).exists():
            seq += 1
            contract_id = f"CTR-{str(seq).zfill(4)}"

        contract = serializer.save(
            contract_id=contract_id,
            created_by=self.request.user,
        )

        record_audit(
            actor=self.request.user,
            action='Contract Created',
            target_type='Contract',
            target_id=contract.contract_id,
            description=f'Created contract {contract.name} with {contract.vendor.name}',
        )
        VendorHistory.objects.create(
            vendor=contract.vendor,
            action='Contract Added',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Created {contract.get_contract_type_display()}: {contract.name} ({contract.contract_id})',
        )


class ContractDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Contract.objects.select_related('vendor').all()
    serializer_class = ContractSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [CanViewVendors()]
        return [CanManageVendors()]

    def perform_update(self, serializer):
        old_end_date = self.get_object().end_date
        contract = serializer.save()

        renewal_note = ""
        if 'end_date' in serializer.validated_data and serializer.validated_data['end_date'] != old_end_date:
            renewal_note = f" (End date changed from {old_end_date} to {contract.end_date})"

        record_audit(
            actor=self.request.user,
            action='Contract Updated',
            target_type='Contract',
            target_id=contract.contract_id,
            description=f'Updated contract {contract.name}{renewal_note}',
        )
        VendorHistory.objects.create(
            vendor=contract.vendor,
            action='Contract Updated',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Updated contract {contract.name}{renewal_note}',
        )

    def perform_destroy(self, instance):
        contract_id = instance.contract_id
        contract_name = instance.name
        vendor = instance.vendor
        instance.delete()

        record_audit(
            actor=self.request.user,
            action='Contract Deleted',
            target_type='Contract',
            target_id=contract_id,
            description=f'Deleted contract {contract_name} ({contract_id})',
        )
        VendorHistory.objects.create(
            vendor=vendor,
            action='Contract Deleted',
            actor=self.request.user,
            actor_name=self.request.user.full_name,
            details=f'Deleted contract {contract_name}',
        )
