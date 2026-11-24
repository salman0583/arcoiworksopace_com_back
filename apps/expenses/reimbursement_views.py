from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.core.services import record_audit
from .models import Reimbursement, ReimbursementStatus
from .reimbursement_serializers import (
    ReimbursementListSerializer,
    ReimbursementDetailSerializer,
    ReimbursementCreateSerializer,
    ReimbursementApproveSerializer,
    ReimbursementRejectSerializer,
    ReimbursementMarkPaidSerializer,
)
from .reimbursement_services import (
    approve_reimbursement,
    reject_reimbursement,
    mark_reimbursement_paid,
)
from .reimbursement_pdf import generate_reimbursement_pdf


class ReimbursementViewSet(viewsets.ModelViewSet):
    """
    ViewSet for digital Reimbursement Forms.
    Matches the company's physical reimbursement form workflow.
    """
    queryset = Reimbursement.objects.select_related(
        'applicant_user',
        'employee',
        'approved_by',
        'rejected_by',
        'paid_by',
        'expense_transaction'
    ).prefetch_related('items').all()
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action == 'create':
            return ReimbursementCreateSerializer
        if self.action in ['retrieve', 'approve', 'reject', 'mark_paid']:
            return ReimbursementDetailSerializer
        return ReimbursementListSerializer

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()

        # Filtering permissions: regular employees only see their own claims
        is_management = user.role in [Role.SUPER_ADMIN, Role.IT_ADMIN, Role.IT_SUPPORT]
        my_only = self.request.query_params.get('my_only', '').lower() in ['true', '1']

        if not is_management or my_only:
            qs = qs.filter(applicant_user=user)

        # Query parameter filters
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                models_q_search(search)
            )

        start_date = self.request.query_params.get('start_date')
        if start_date:
            qs = qs.filter(application_date__gte=start_date)

        end_date = self.request.query_params.get('end_date')
        if end_date:
            qs = qs.filter(application_date__lte=end_date)

        return qs

    def create(self, request, *args, **kwargs):
        serializer = ReimbursementCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        detail_serializer = ReimbursementDetailSerializer(instance)
        return Response(detail_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, pk=None):
        """
        POST /api/v1/expenses/reimbursements/{id}/approve/
        Authorize a pending reimbursement claim with approver digital signature.
        """
        if request.user.role not in [Role.SUPER_ADMIN, Role.IT_ADMIN]:
            raise PermissionDenied("Only Administrators / Authorized Approvers can approve reimbursement claims.")

        serializer = ReimbursementApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        reimbursement = self.get_object()
        try:
            approved = approve_reimbursement(
                reimbursement=reimbursement,
                approver=request.user,
                manager_signature=serializer.validated_data.get('manager_signature', ''),
                approver_name=serializer.validated_data.get('approver_name', '')
            )
        except Exception as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        detail_serializer = ReimbursementDetailSerializer(approved)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='reject')
    def reject(self, request, pk=None):
        """
        POST /api/v1/expenses/reimbursements/{id}/reject/
        Reject a pending reimbursement claim with justification reason.
        """
        if request.user.role not in [Role.SUPER_ADMIN, Role.IT_ADMIN]:
            raise PermissionDenied("Only Administrators / Authorized Approvers can reject reimbursement claims.")

        serializer = ReimbursementRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        reimbursement = self.get_object()
        try:
            rejected = reject_reimbursement(
                reimbursement=reimbursement,
                actor=request.user,
                reason=serializer.validated_data['reason']
            )
        except Exception as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        detail_serializer = ReimbursementDetailSerializer(rejected)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='mark-paid')
    def mark_paid(self, request, pk=None):
        """
        POST /api/v1/expenses/reimbursements/{id}/mark-paid/
        Mark an approved claim as paid and disburse funds.
        """
        if request.user.role not in [Role.SUPER_ADMIN, Role.IT_ADMIN]:
            raise PermissionDenied("Only Finance / Super Administrators can disburse reimbursement funds.")

        serializer = ReimbursementMarkPaidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        reimbursement = self.get_object()
        try:
            paid = mark_reimbursement_paid(
                reimbursement=reimbursement,
                actor=request.user,
                payment_method=serializer.validated_data.get('payment_method'),
                payment_reference=serializer.validated_data.get('payment_reference', ''),
                record_in_cash_ledger=serializer.validated_data.get('record_in_cash_ledger', True),
            )
        except Exception as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        detail_serializer = ReimbursementDetailSerializer(paid)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='pdf')
    def pdf(self, request, pk=None):
        """
        GET /api/v1/expenses/reimbursements/{id}/pdf/
        Generates and downloads the official company reimbursement form PDF.
        """
        reimbursement = self.get_object()
        stream = generate_reimbursement_pdf(reimbursement)

        record_audit(
            actor=request.user,
            action="Reimbursement PDF Downloaded",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Generated and downloaded PDF for {reimbursement.reimbursement_number}"
        )

        filename = f"{reimbursement.reimbursement_number}_Form.pdf"
        response = HttpResponse(stream.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        """
        POST /api/v1/expenses/reimbursements/{id}/cancel/
        Cancel a pending reimbursement claim.
        """
        reimbursement = self.get_object()
        if reimbursement.applicant_user != request.user and request.user.role not in [Role.SUPER_ADMIN, Role.IT_ADMIN]:
            raise PermissionDenied("You do not have permission to cancel this reimbursement.")

        if reimbursement.status not in [ReimbursementStatus.DRAFT, ReimbursementStatus.PENDING_APPROVAL]:
            return Response({'detail': f"Cannot cancel claim in status '{reimbursement.get_status_display()}'."}, status=status.HTTP_400_BAD_REQUEST)

        reimbursement.status = ReimbursementStatus.CANCELLED
        reimbursement.save(update_fields=['status', 'updated_at'])

        record_audit(
            actor=request.user,
            action="Reimbursement Cancelled",
            target_type="Reimbursement",
            target_id=reimbursement.reimbursement_number,
            description=f"Cancelled reimbursement {reimbursement.reimbursement_number}"
        )

        detail_serializer = ReimbursementDetailSerializer(reimbursement)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)


def models_q_search(term: str):
    from django.db.models import Q
    return (
        Q(reimbursement_number__icontains=term) |
        Q(employee_name__icontains=term) |
        Q(employee_id_code__icontains=term) |
        Q(department_name__icontains=term) |
        Q(purpose__icontains=term)
    )
