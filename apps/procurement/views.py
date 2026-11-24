import os
import logging
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Count
from django.utils import timezone
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.pagination import PageNumberPagination

from .models import (
    ProcurementRequest,
    ProcurementQuotation,
    ProcurementQuotationItem,
    ProcurementReceivingLog,
    RequestType,
    ProcurementStatus,
    ProcurementPriority,
    ReceivingCondition,
)
from .services import (
    parse_quotation_file,
    build_quotation_comparison,
    normalize_item_name,
    QuotationValidationError,
)
from .serializers import (
    ProcurementListSerializer,
    ProcurementDetailSerializer,
    ProcurementCreateSerializer,
    ProcurementOrderSerializer,
    ProcurementReceivingSerializer,
    AssetCreateFromProcurementSerializer,
    SoftwareUpdateFromProcurementSerializer,
    ProcurementReceivingLogSerializer,
    ProcurementQuotationSerializer,
    ProcurementQuotationCreateSerializer,
)
from .permissions import (
    CanViewProcurement,
    CanManageProcurement,
    CanCreateProcurement,
    CanApproveProcurement,
)
from apps.accounts.models import Role, User
from apps.assets.models import Asset, AssetType, AssetStatus, AssetCondition
from apps.vendors.models import Vendor
from apps.software.models import Software
from apps.core.services import record_audit, create_notification

logger = logging.getLogger('apps.procurement')


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def get_user_procurement_queryset(user):
    """
    Employees only see procurements they requested or were requested for them.
    IT Support, IT Admin, Super Admin can see all procurements.
    """
    qs = ProcurementRequest.objects.select_related(
        'requester', 'requested_for', 'department', 'preferred_vendor', 'actual_vendor', 'selected_quotation', 'approved_by', 'rejected_by', 'selected_by'
    ).prefetch_related('quotations', 'quotations__vendor', 'created_assets', 'receiving_logs', 'receiving_logs__received_by')

    if user.role == Role.EMPLOYEE:
        return qs.filter(Q(requester=user) | Q(requested_for__user=user))
    return qs


class ProcurementListView(APIView):
    """
    GET /api/v1/procurement/ — List procurement requests with search & filters.
    POST /api/v1/procurement/ — Create a new procurement request.
    """
    permission_classes = [IsAuthenticated, CanViewProcurement]
    pagination_class = StandardPagination

    def get(self, request):
        qs = get_user_procurement_queryset(request.user)

        # Filters
        search = request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(request_id__icontains=search) |
                Q(item_name__icontains=search) |
                Q(description__icontains=search) |
                Q(requester__first_name__icontains=search) |
                Q(requester__last_name__icontains=search) |
                Q(requester__email__icontains=search) |
                Q(order_number__icontains=search)
            )

        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        type_param = request.query_params.get('request_type')
        if type_param:
            qs = qs.filter(request_type=type_param)

        priority_param = request.query_params.get('priority')
        if priority_param:
            qs = qs.filter(priority=priority_param)

        vendor_param = request.query_params.get('vendor')
        if vendor_param:
            qs = qs.filter(Q(actual_vendor_id=vendor_param) | Q(preferred_vendor_id=vendor_param))

        date_from = request.query_params.get('date_from') or request.query_params.get('start_date')
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)

        date_to = request.query_params.get('date_to') or request.query_params.get('end_date')
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = ProcurementListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = ProcurementCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        procurement = serializer.save()

        # Audit log
        record_audit(
            actor=request.user,
            action='Procurement Created',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Created procurement request {procurement.request_id} for {procurement.item_name} (Qty: {procurement.quantity})',
        )

        # Notify IT Admins if submitted by an employee
        if request.user.role == Role.EMPLOYEE:
            it_admins = User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN], is_active=True)
            for admin_user in it_admins:
                create_notification(
                    recipient=admin_user,
                    title=f'New Procurement Request: {procurement.request_id}',
                    message=f'{request.user.full_name} submitted a purchase request for {procurement.item_name}.',
                )

        detail_serializer = ProcurementDetailSerializer(procurement)
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)


class ProcurementDetailView(APIView):
    """
    GET /api/v1/procurement/{id}/ — Retrieve full procurement details.
    PATCH /api/v1/procurement/{id}/ — Update procurement request fields.
    """
    permission_classes = [IsAuthenticated, CanViewProcurement]

    def get_object(self, pk, user):
        qs = get_user_procurement_queryset(user)
        try:
            return qs.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return None

    def get(self, request, pk):
        procurement = self.get_object(pk, request.user)
        if not procurement:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ProcurementDetailSerializer(procurement)
        return Response(serializer.data)

    def patch(self, request, pk):
        procurement = self.get_object(pk, request.user)
        if not procurement:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Employees can only edit their own draft requests
        if request.user.role == Role.EMPLOYEE and procurement.requester != request.user:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
        if request.user.role == Role.EMPLOYEE and procurement.status not in [ProcurementStatus.DRAFT, ProcurementStatus.SUBMITTED]:
            return Response({'detail': 'Cannot edit a request that has already been reviewed or approved.'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = ProcurementCreateSerializer(procurement, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        record_audit(
            actor=request.user,
            action='Procurement Updated',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Updated procurement request {procurement.request_id}',
        )

        detail_serializer = ProcurementDetailSerializer(procurement)
        return Response(detail_serializer.data)


class ProcurementQuotationListCreateView(APIView):
    """
    GET /api/v1/procurement/{id}/quotations/ — List all vendor quotations for request.
    POST /api/v1/procurement/{id}/quotations/ — Add a new vendor quotation with optional file attachment.
    If an Excel or CSV file is attached, line items are automatically parsed, validated, and normalized.
    """
    permission_classes = [IsAuthenticated, CanViewProcurement]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        try:
            procurement = get_user_procurement_queryset(request.user).get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        quotations = procurement.quotations.select_related('vendor', 'selected_by', 'uploaded_by').prefetch_related('items').all()
        serializer = ProcurementQuotationSerializer(quotations, many=True)
        return Response(serializer.data)

    def post(self, request, pk):
        if request.user.role not in [Role.IT_ADMIN, Role.SUPER_ADMIN]:
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if procurement.status in [ProcurementStatus.CANCELLED, ProcurementStatus.REJECTED]:
            return Response({'detail': f'Cannot add quotation to {procurement.status} request.'}, status=status.HTTP_400_BAD_REQUEST)

        # Check if a spreadsheet file is attached
        attachment = request.FILES.get('attachment')
        parsed_items = None
        if attachment:
            ext = os.path.splitext(attachment.name)[1].lower()
            if ext in ['.xlsx', '.xls', '.csv']:
                try:
                    # Parse spreadsheet
                    parsed_items = parse_quotation_file(attachment, attachment.name)
                    # Reset file pointer for standard file saving
                    attachment.seek(0)
                except QuotationValidationError as e:
                    logger.warning(f"Validation error in quotation spreadsheet: {e}")
                    return Response({
                        'success': False,
                        'error': 'quotation_validation_error',
                        'message': f"Quotation file contains {len(e.structured_errors)} validation issue(s).",
                        'attachment': [err['message'] for err in e.structured_errors],
                        'errors': e.structured_errors,
                    }, status=status.HTTP_400_BAD_REQUEST)
                except ValidationError as e:
                    logger.warning(f"Error parsing quotation file: {e}")
                    msg = e.messages if hasattr(e, 'messages') else [str(e)]
                    return Response({
                        'success': False,
                        'error': 'quotation_validation_error',
                        'message': str(e),
                        'attachment': msg,
                        'errors': [{
                            'row': None,
                            'item': None,
                            'field': 'file',
                            'problem': str(e),
                            'expected': 'Valid quotation file',
                            'message': str(e),
                        }],
                    }, status=status.HTTP_400_BAD_REQUEST)
                except Exception as e:
                    logger.warning(f"Error parsing quotation file: {e}")
                    return Response({
                        'success': False,
                        'error': 'quotation_validation_error',
                        'message': str(e),
                        'attachment': [str(e)],
                        'errors': [{
                            'row': None,
                            'item': None,
                            'field': 'file',
                            'problem': str(e),
                            'expected': 'Valid quotation file',
                            'message': str(e),
                        }],
                    }, status=status.HTTP_400_BAD_REQUEST)

        # Prepare request data
        data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)

        # If total amount was not provided or 0, but spreadsheet items exist, compute total from line items
        if parsed_items and (not data.get('total_amount') or float(data.get('total_amount', 0)) <= 0):
            items_total = sum(item['line_total'] for item in parsed_items)
            data['total_amount'] = str(items_total)

        # Auto-generate quotation number if missing or blank
        if not data.get('quotation_number') or not str(data.get('quotation_number')).strip():
            try:
                from apps.vendors.models import Vendor
                v_obj = Vendor.objects.get(pk=data.get('vendor'))
                v_code = ''.join(c for c in v_obj.name if c.isalnum())[:4].upper()
            except Exception:
                v_code = 'VND'
            count = procurement.quotations.count() + 1
            data['quotation_number'] = f"Q-{v_code}-{procurement.request_id[-4:]}-{count:02d}"

        serializer = ProcurementQuotationCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            quotation = serializer.save(
                procurement=procurement,
                uploaded_by=request.user,
            )

            # Populate ProcurementQuotationItem rows
            if parsed_items:
                item_objects = [
                    ProcurementQuotationItem(
                        quotation=quotation,
                        item_name=item['item_name'],
                        normalized_name=item['normalized_name'],
                        description=item.get('description', ''),
                        quantity=item['quantity'],
                        unit_price=item['unit_price'],
                        line_total=item['line_total'],
                        row_number=item['row_number'],
                        match_key=item['match_key'],
                    )
                    for item in parsed_items
                ]
                ProcurementQuotationItem.objects.bulk_create(item_objects)
            else:
                # Create a single line item for non-spreadsheet or manual quotes
                unit_p = quotation.unit_price or (quotation.total_amount / Decimal(str(procurement.quantity or 1)))
                ProcurementQuotationItem.objects.create(
                    quotation=quotation,
                    item_name=procurement.item_name,
                    normalized_name=normalize_item_name(procurement.item_name),
                    description=quotation.notes or '',
                    quantity=procurement.quantity,
                    unit_price=unit_p,
                    line_total=quotation.total_amount,
                    row_number=1,
                    match_key=normalize_item_name(procurement.item_name),
                )

            # Update status if in early stages
            if procurement.status in [ProcurementStatus.SUBMITTED, ProcurementStatus.UNDER_REVIEW]:
                procurement.status = ProcurementStatus.QUOTATIONS_RECEIVED
                procurement.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Quotation Added',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Added quotation {quotation.quotation_number} from {quotation.vendor.name} (Amount: ₹{quotation.total_amount}) to {procurement.request_id}',
        )

        return Response(ProcurementQuotationSerializer(quotation).data, status=status.HTTP_201_CREATED)


class ProcurementQuotationComparisonView(APIView):
    """
    GET /api/v1/procurement/{id}/quotations/compare/
    Returns item-by-item multi-vendor comparison workspace data.
    """
    permission_classes = [IsAuthenticated, CanViewProcurement]

    def get(self, request, pk):
        try:
            procurement = get_user_procurement_queryset(request.user).get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        data = build_quotation_comparison(procurement)
        return Response(data, status=status.HTTP_200_OK)


class ProcurementQuotationResolveMatchView(APIView):
    """
    POST /api/v1/procurement/{id}/quotations/resolve-match/
    Links or separates item lines across vendor quotations for manual match override.
    """
    permission_classes = [IsAuthenticated, CanManageProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        item_ids = request.data.get('item_ids', [])
        target_match_key = request.data.get('match_key', '').strip()

        if not item_ids:
            return Response({'item_ids': ['Please provide at least one item ID.']}, status=status.HTTP_400_BAD_REQUEST)

        items = ProcurementQuotationItem.objects.filter(quotation__procurement=procurement, id__in=item_ids)
        if not items.exists():
            return Response({'detail': 'No matching quotation items found.'}, status=status.HTTP_404_NOT_FOUND)

        if not target_match_key:
            for it in items:
                it.match_key = it.normalized_name
                it.save(update_fields=['match_key', 'updated_at'])
        else:
            items.update(match_key=target_match_key)

        return Response(build_quotation_comparison(procurement), status=status.HTTP_200_OK)



class ProcurementQuotationDetailView(APIView):
    """
    GET /api/v1/procurement/{id}/quotations/{qid}/ — View quotation.
    PATCH /api/v1/procurement/{id}/quotations/{qid}/ — Edit quotation.
    DELETE /api/v1/procurement/{id}/quotations/{qid}/ — Delete quotation.
    """
    permission_classes = [IsAuthenticated, CanManageProcurement]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_object(self, pk, qid):
        try:
            return ProcurementQuotation.objects.select_related('vendor', 'selected_by', 'uploaded_by').get(procurement_id=pk, pk=qid)
        except ProcurementQuotation.DoesNotExist:
            return None

    def get(self, request, pk, qid):
        quotation = self.get_object(pk, qid)
        if not quotation:
            return Response({'detail': 'Quotation not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(ProcurementQuotationSerializer(quotation).data)

    def patch(self, request, pk, qid):
        quotation = self.get_object(pk, qid)
        if not quotation:
            return Response({'detail': 'Quotation not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProcurementQuotationCreateSerializer(quotation, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        record_audit(
            actor=request.user,
            action='Quotation Updated',
            target_type='Procurement',
            target_id=quotation.procurement.request_id,
            description=f'Updated quotation {quotation.quotation_number} from {quotation.vendor.name}',
        )
        return Response(ProcurementQuotationSerializer(quotation).data)

    def delete(self, request, pk, qid):
        quotation = self.get_object(pk, qid)
        if not quotation:
            return Response({'detail': 'Quotation not found.'}, status=status.HTTP_404_NOT_FOUND)

        procurement = quotation.procurement
        if quotation.is_selected or procurement.selected_quotation_id == quotation.id:
            return Response({'detail': 'Cannot delete the currently selected quotation. Please select a different quotation or clear selection first.'}, status=status.HTTP_400_BAD_REQUEST)

        q_num = quotation.quotation_number
        v_name = quotation.vendor.name
        quotation.delete()

        record_audit(
            actor=request.user,
            action='Quotation Removed',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Removed quotation {q_num} ({v_name}) from {procurement.request_id}',
        )
        return Response({'success': True, 'message': 'Quotation deleted successfully.'}, status=status.HTTP_200_OK)


class ProcurementSelectQuotationView(APIView):
    """
    POST /api/v1/procurement/{id}/select-quotation/
    Selects a winning vendor quotation for this purchase request, records commercial terms and justification,
    while preserving all other quotations as historical alternatives.
    """
    permission_classes = [IsAuthenticated, CanManageProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        quotation_id = request.data.get('quotation_id')
        selection_reason = request.data.get('selection_reason', '').strip()

        if not quotation_id:
            return Response({'quotation_id': ['This field is required.']}, status=status.HTTP_400_BAD_REQUEST)

        try:
            quotation = procurement.quotations.get(pk=quotation_id)
        except ProcurementQuotation.DoesNotExist:
            return Response({'quotation_id': ['Quotation does not belong to this procurement request.']}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            # Reset previously selected quotations
            procurement.quotations.filter(is_selected=True).update(
                is_selected=False,
                selection_notes='',
                selected_by=None,
                selected_at=None,
            )

            # Mark this quotation selected
            quotation.is_selected = True
            quotation.selection_notes = selection_reason
            quotation.selected_by = request.user
            quotation.selected_at = timezone.now()
            quotation.save()

            # Update procurement header
            procurement.selected_quotation = quotation
            procurement.actual_vendor = quotation.vendor
            procurement.actual_unit_cost = quotation.unit_price or (quotation.total_amount / Decimal(str(procurement.quantity)))
            procurement.actual_total_cost = quotation.total_amount
            procurement.selection_reason = selection_reason
            procurement.selection_date = timezone.now()
            procurement.selected_by = request.user

            # If under review or submitted, update status to quotations_received
            if procurement.status in [ProcurementStatus.DRAFT, ProcurementStatus.SUBMITTED, ProcurementStatus.UNDER_REVIEW]:
                procurement.status = ProcurementStatus.QUOTATIONS_RECEIVED

            procurement.save()

        record_audit(
            actor=request.user,
            action='Vendor Selected',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Selected vendor {quotation.vendor.name} (Quotation {quotation.quotation_number}, Amount: ₹{quotation.total_amount}) for {procurement.request_id}. Reason: {selection_reason or "N/A"}',
        )

        return Response(ProcurementDetailSerializer(procurement).data, status=status.HTTP_200_OK)


class ProcurementSubmitView(APIView):
    """POST /api/v1/procurement/{id}/submit/ — Submit draft request for review."""
    permission_classes = [IsAuthenticated, CanViewProcurement]

    def post(self, request, pk):
        try:
            procurement = get_user_procurement_queryset(request.user).get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if procurement.status != ProcurementStatus.DRAFT:
            return Response({'detail': f'Cannot submit request in status "{procurement.status}".'}, status=status.HTTP_400_BAD_REQUEST)

        procurement.status = ProcurementStatus.SUBMITTED
        procurement.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Submitted',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Submitted request {procurement.request_id} for IT review',
        )

        # Notify IT Admins
        it_admins = User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN], is_active=True)
        for admin_user in it_admins:
            create_notification(
                recipient=admin_user,
                title=f'Procurement Submitted: {procurement.request_id}',
                message=f'Request for {procurement.item_name} has been submitted for approval.',
            )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementReviewView(APIView):
    """POST /api/v1/procurement/{id}/review/ — Mark request under review."""
    permission_classes = [IsAuthenticated, CanApproveProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        procurement.status = ProcurementStatus.UNDER_REVIEW
        procurement.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Under Review',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Request {procurement.request_id} placed under review by {request.user.full_name}',
        )
        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementApproveView(APIView):
    """POST /api/v1/procurement/{id}/approve/ — Approve procurement request."""
    permission_classes = [IsAuthenticated, CanApproveProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        if procurement.status in [ProcurementStatus.APPROVED, ProcurementStatus.ORDERED, ProcurementStatus.RECEIVED, ProcurementStatus.COMPLETED]:
            return Response({'detail': 'Request is already approved or further in lifecycle.'}, status=status.HTTP_400_BAD_REQUEST)

        comment = request.data.get('approval_comment', '')

        procurement.status = ProcurementStatus.APPROVED
        procurement.approved_by = request.user
        procurement.approved_date = timezone.now()
        procurement.approval_comment = comment
        procurement.save(update_fields=['status', 'approved_by', 'approved_date', 'approval_comment', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Approved',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Approved request {procurement.request_id} for {procurement.item_name}',
        )

        # Notify requester
        create_notification(
            recipient=procurement.requester,
            title=f'Procurement Request Approved: {procurement.request_id}',
            message=f'Your request for {procurement.item_name} has been approved.',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementRejectView(APIView):
    """POST /api/v1/procurement/{id}/reject/ — Reject procurement request."""
    permission_classes = [IsAuthenticated, CanApproveProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        comment = request.data.get('approval_comment', '').strip()
        if not comment:
            return Response({'approval_comment': ['Please provide a reason for rejection.']}, status=status.HTTP_400_BAD_REQUEST)

        procurement.status = ProcurementStatus.REJECTED
        procurement.rejected_by = request.user
        procurement.rejected_date = timezone.now()
        procurement.approval_comment = comment
        procurement.save(update_fields=['status', 'rejected_by', 'rejected_date', 'approval_comment', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Rejected',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Rejected request {procurement.request_id}: {comment}',
        )

        # Notify requester
        create_notification(
            recipient=procurement.requester,
            title=f'Procurement Request Rejected: {procurement.request_id}',
            message=f'Your request for {procurement.item_name} was rejected: {comment}',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementOrderView(APIView):
    """POST /api/v1/procurement/{id}/order/ — Record purchase order and vendor selection."""
    permission_classes = [IsAuthenticated, CanManageProcurement]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProcurementOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            vendor = Vendor.objects.get(pk=data['actual_vendor_id'])
        except Vendor.DoesNotExist:
            return Response({'actual_vendor_id': ['Vendor not found.']}, status=status.HTTP_400_BAD_REQUEST)

        procurement.order_number = data['order_number']
        procurement.order_date = data['order_date']
        procurement.actual_vendor = vendor
        procurement.expected_delivery_date = data.get('expected_delivery_date')
        if data.get('actual_unit_cost') is not None:
            procurement.actual_unit_cost = data['actual_unit_cost']
            procurement.actual_total_cost = data['actual_unit_cost'] * procurement.quantity
        if data.get('payment_terms'):
            procurement.payment_terms = data['payment_terms']
        if data.get('delivery_address'):
            procurement.delivery_address = data['delivery_address']
        if data.get('order_notes'):
            procurement.order_notes = data['order_notes']
        if 'order_document' in request.FILES:
            procurement.order_document = request.FILES['order_document']

        procurement.status = ProcurementStatus.ORDERED
        procurement.save()

        record_audit(
            actor=request.user,
            action='Procurement Ordered',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Recorded purchase order {procurement.order_number} with vendor {vendor.name} for {procurement.request_id}',
        )

        # Notify requester
        create_notification(
            recipient=procurement.requester,
            title=f'Order Placed: {procurement.request_id}',
            message=f'An order ({procurement.order_number}) has been placed with {vendor.name}. Expected delivery: {procurement.expected_delivery_date or "TBD"}.',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementReceiveView(APIView):
    """POST /api/v1/procurement/{id}/receive/ — Record delivery / partial or full receiving."""
    permission_classes = [IsAuthenticated, CanManageProcurement]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProcurementReceivingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        qty = data['quantity_received']
        pending = procurement.pending_quantity

        if qty > pending:
            return Response({
                'quantity_received': [f'Cannot receive {qty} unit(s). Remaining pending quantity is {pending}.']
            }, status=status.HTTP_400_BAD_REQUEST)

        received_date = data.get('received_date') or timezone.localdate()
        if hasattr(received_date, 'date') and not isinstance(received_date, timezone.datetime.date):
            received_date = received_date.date()

        # Create receiving log
        log = ProcurementReceivingLog.objects.create(
            procurement=procurement,
            received_date=received_date,
            quantity_received=qty,
            condition=data.get('condition', ReceivingCondition.GOOD),
            notes=data.get('notes', ''),
            receiving_document=request.FILES.get('receiving_document'),
            received_by=request.user,
        )

        # Increment received quantity
        procurement.received_quantity += qty
        if procurement.is_fully_received:
            procurement.status = ProcurementStatus.RECEIVED
            procurement.actual_delivery_date = received_date
        else:
            procurement.status = ProcurementStatus.PARTIALLY_RECEIVED

        procurement.save(update_fields=['received_quantity', 'status', 'actual_delivery_date', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Receiving Logged',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Received {qty} unit(s) for {procurement.request_id} ({procurement.received_quantity}/{procurement.quantity} total)',
        )

        # Notify requester
        create_notification(
            recipient=procurement.requester,
            title=f'Procurement Delivery: {procurement.request_id}',
            message=f'Received {qty} unit(s) of {procurement.item_name}. Total received: {procurement.received_quantity} of {procurement.quantity}.',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementCreateAssetView(APIView):
    """
    POST /api/v1/procurement/{id}/create-asset/
    Create a physical hardware Asset in existing Asset Management from this procurement.
    Pre-fills vendor, purchase date, purchase price, and links procurement_request.
    """
    permission_classes = [IsAuthenticated, CanManageProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = AssetCreateFromProcurementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Check asset_tag uniqueness
        tag = data['asset_tag'].strip()
        if Asset.objects.filter(asset_tag=tag).exists():
            return Response({'asset_tag': [f'Asset tag {tag} already exists.']}, status=status.HTTP_400_BAD_REQUEST)

        try:
            asset_type = AssetType.objects.get(pk=data['asset_type_id'])
        except AssetType.DoesNotExist:
            return Response({'asset_type_id': ['Asset type not found.']}, status=status.HTTP_400_BAD_REQUEST)

        vendor_obj = None
        if data.get('vendor_supplier_id'):
            try:
                vendor_obj = Vendor.objects.get(pk=data['vendor_supplier_id'])
            except Vendor.DoesNotExist:
                pass
        elif procurement.actual_vendor:
            vendor_obj = procurement.actual_vendor

        asset = Asset.objects.create(
            asset_tag=tag,
            asset_type=asset_type,
            name=data['name'],
            manufacturer=data['manufacturer'],
            model=data['model'],
            serial_number=data.get('serial_number', ''),
            status=AssetStatus.AVAILABLE,
            condition=AssetCondition.NEW,
            location='Dubai, UAE',
            purchase_date=data.get('purchase_date') or procurement.actual_delivery_date or procurement.order_date or timezone.now().date(),
            purchase_price=data.get('purchase_price') or procurement.actual_unit_cost or procurement.estimated_unit_cost,
            vendor=data.get('vendor') or (vendor_obj.name if vendor_obj else ''),
            vendor_supplier=vendor_obj,
            warranty_start_date=data.get('warranty_start_date'),
            warranty_end_date=data.get('warranty_end_date'),
            notes=data.get('notes', '') or f'Created from Procurement {procurement.request_id}',
            procurement_request=procurement,
        )

        record_audit(
            actor=request.user,
            action='Asset Created from Procurement',
            target_type='Asset',
            target_id=asset.asset_tag,
            description=f'Created asset {asset.asset_tag} ({asset.name}) from procurement {procurement.request_id}',
        )

        return Response({
            'success': True,
            'asset_id': asset.id,
            'asset_tag': asset.asset_tag,
            'status': asset.status,
            'procurement_id': procurement.id,
        }, status=status.HTTP_201_CREATED)


class ProcurementUpdateSoftwareView(APIView):
    """
    POST /api/v1/procurement/{id}/update-software/
    Updates existing Software Management record with additional purchased license seats.
    """
    permission_classes = [IsAuthenticated, CanManageProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = SoftwareUpdateFromProcurementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            software = Software.objects.get(pk=data['software_id'])
        except Software.DoesNotExist:
            return Response({'software_id': ['Software record not found.']}, status=status.HTTP_400_BAD_REQUEST)

        add_qty = data['additional_licenses']
        old_total = software.total_licenses
        software.total_licenses += add_qty
        software.save(update_fields=['total_licenses', 'updated_at'])
        software.sync_status_and_counts(save=True)

        # Link to procurement
        procurement.linked_software = software
        procurement.save(update_fields=['linked_software', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Software Licenses Updated from Procurement',
            target_type='Software',
            target_id=software.software_id,
            description=f'Added {add_qty} licenses to {software.name} from procurement {procurement.request_id} (Total: {old_total} → {software.total_licenses})',
        )

        return Response({
            'success': True,
            'software_id': software.id,
            'software_code': software.software_id,
            'name': software.name,
            'old_total_licenses': old_total,
            'new_total_licenses': software.total_licenses,
            'available_licenses': software.available_licenses,
        })


class ProcurementCompleteView(APIView):
    """POST /api/v1/procurement/{id}/complete/ — Mark procurement completed."""
    permission_classes = [IsAuthenticated, CanManageProcurement]

    def post(self, request, pk):
        try:
            procurement = ProcurementRequest.objects.get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        procurement.status = ProcurementStatus.COMPLETED
        procurement.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Completed',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Completed procurement {procurement.request_id}',
        )

        # Notify requester
        create_notification(
            recipient=procurement.requester,
            title=f'Procurement Completed: {procurement.request_id}',
            message=f'Procurement request for {procurement.item_name} is now finalized and completed.',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementCancelView(APIView):
    """POST /api/v1/procurement/{id}/cancel/ — Cancel procurement request."""
    permission_classes = [IsAuthenticated, CanViewProcurement]

    def post(self, request, pk):
        try:
            procurement = get_user_procurement_queryset(request.user).get(pk=pk)
        except ProcurementRequest.DoesNotExist:
            return Response({'detail': 'Procurement request not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Employee can only cancel their own unapproved requests
        if request.user.role == Role.EMPLOYEE:
            if procurement.requester != request.user:
                return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)
            if procurement.status not in [ProcurementStatus.DRAFT, ProcurementStatus.SUBMITTED]:
                return Response({'detail': 'Cannot cancel a request that has already been approved.'}, status=status.HTTP_400_BAD_REQUEST)

        reason = request.data.get('reason', '').strip()
        procurement.status = ProcurementStatus.CANCELLED
        if reason:
            procurement.notes = f"{procurement.notes}\n[Cancelled]: {reason}".strip()
        procurement.save(update_fields=['status', 'notes', 'updated_at'])

        record_audit(
            actor=request.user,
            action='Procurement Cancelled',
            target_type='Procurement',
            target_id=procurement.request_id,
            description=f'Cancelled procurement {procurement.request_id}. Reason: {reason or "None"}',
        )

        return Response(ProcurementDetailSerializer(procurement).data)


class ProcurementStatsView(APIView):
    """GET /api/v1/procurement/stats/ — KPI metrics for procurement dashboard."""
    permission_classes = [IsAuthenticated, CanViewProcurement]

    def get(self, request):
        qs = get_user_procurement_queryset(request.user)

        pending_approval = qs.filter(status__in=[ProcurementStatus.SUBMITTED, ProcurementStatus.UNDER_REVIEW, ProcurementStatus.PENDING_APPROVAL]).count()
        quotations_pending = qs.filter(status__in=[ProcurementStatus.UNDER_REVIEW, ProcurementStatus.QUOTATIONS_RECEIVED]).count()
        approved = qs.filter(status=ProcurementStatus.APPROVED).count()
        ordered = qs.filter(status=ProcurementStatus.ORDERED).count()
        partially_received = qs.filter(status=ProcurementStatus.PARTIALLY_RECEIVED).count()
        received = qs.filter(status=ProcurementStatus.RECEIVED).count()
        completed = qs.filter(status=ProcurementStatus.COMPLETED).count()
        total = qs.count()

        return Response({
            'pending_approval': pending_approval,
            'quotations_pending': quotations_pending,
            'approved': approved,
            'ordered': ordered,
            'partially_received': partially_received,
            'received': received,
            'completed': completed,
            'total': total,
        })
