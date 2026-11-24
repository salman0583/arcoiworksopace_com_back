import csv
import io
import re
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from rest_framework import generics, filters, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from django_filters.rest_framework import DjangoFilterBackend
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404

from apps.accounts.models import Role
from apps.accounts.permissions import IsITSupportOrAbove, IsITAdminOrAbove, IsOperationalStaff
from apps.core.pagination import StandardResultsSetPagination
from apps.core.services import record_audit, create_notification
from apps.employees.models import Employee

from .models import (
    Asset,
    AssetType,
    AssetStatus,
    AssetCondition,
    AssetCategory,
    AssetAcknowledgementStatus,
    AssetAssignmentHistory,
    AssetActivityLog,
    generate_next_asset_tag,
    get_asset_business_order_case,
    get_asset_type_order_case,
)
from .serializers import (
    AssetTypeSerializer,
    AssetListSerializer,
    AssetDetailSerializer,
    AssetCreateUpdateSerializer,
    AssetAssignSerializer,
    AssetReturnSerializer,
    AssetReassignSerializer,
    AssetStatusChangeSerializer,
    MyAssetSerializer,
)
from .labels import (
    generate_single_label_pdf,
    generate_sheet_labels_pdf,
)
from .reports import (
    REPORT_TYPES,
    get_asset_report_queryset,
    get_asset_reports_summary,
    generate_asset_excel_report,
    generate_asset_word_report,
    generate_asset_handover_slip,
)

import logging

logger = logging.getLogger('apps.assets')



# ── Asset Types ───────────────────────────────────────────────────────────────

class AssetTypeListView(generics.ListAPIView):
    """GET /api/v1/assets/types/ — List active asset types in standard business display order."""
    serializer_class = AssetTypeSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return AssetType.objects.filter(is_active=True).annotate(
            _bo=get_asset_type_order_case()
        ).order_by('_bo', 'name')


# ── Asset Directory (List & Create) ───────────────────────────────────────────

class AssetListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/assets/ — List assets with search, filters, pagination (IT Staff only)
    POST /api/v1/assets/ — Create asset (IT Admin & Super Admin only)
    """
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = [
        'asset_tag',
        'name',
        'manufacturer',
        'model',
        'serial_number',
        'assigned_to__full_name',
        'assigned_to__employee_id',
    ]
    filterset_fields = ['category', 'asset_type', 'status', 'condition', 'location', 'assigned_to', 'acknowledgement_status']
    ordering_fields = ['asset_tag', 'created_at', 'purchase_date', 'warranty_end_date', 'status']
    ordering = []
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = Asset.objects.select_related('asset_type', 'assigned_to', 'assigned_to__department').all()

        # Custom filter: assigned_to ID
        assigned_to_param = self.request.query_params.get('assigned_to')
        if assigned_to_param:
            qs = qs.filter(assigned_to_id=assigned_to_param)

        # Custom filter: assigned / unassigned
        assigned_param = self.request.query_params.get('assigned')
        if assigned_param is not None:
            if assigned_param.lower() in ['true', '1']:
                qs = qs.filter(assigned_to__isnull=False)
            elif assigned_param.lower() in ['false', '0']:
                qs = qs.filter(assigned_to__isnull=True)

        # Custom filter: warranty state
        warranty_param = self.request.query_params.get('warranty')
        if warranty_param:
            today = timezone.now().date()
            if warranty_param == 'expired':
                qs = qs.filter(warranty_end_date__lt=today)
            elif warranty_param == 'expiring_soon':
                qs = qs.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=30))
            elif warranty_param == 'active':
                qs = qs.filter(warranty_end_date__gt=today + timedelta(days=30))

        # Standard Date Range Filter
        start_date = self.request.query_params.get('start_date') or self.request.query_params.get('date_from')
        if start_date:
            qs = qs.filter(created_at__date__gte=start_date)

        end_date = self.request.query_params.get('end_date') or self.request.query_params.get('date_to')
        if end_date:
            qs = qs.filter(created_at__date__lte=end_date)

        # Annotate standard business display order
        qs = qs.annotate(_business_order=get_asset_business_order_case())

        # If user did not provide an explicit ordering parameter, apply the standard business display order
        if not self.request.query_params.get('ordering'):
            qs = qs.order_by('_business_order', 'asset_tag')

        return qs

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return AssetCreateUpdateSerializer
        return AssetListSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), IsITAdminOrAbove()]
        return [IsAuthenticated(), IsITSupportOrAbove()]

    def perform_create(self, serializer):
        asset = serializer.save()
        logger.info("Asset created: %s (%s) by %s", asset.asset_tag, asset.name, self.request.user.email)
        record_audit(
            actor=self.request.user,
            action='Asset Created',
            target_type='Asset',
            target_id=asset.asset_tag,
            description=f'Created asset {asset.asset_tag}: {asset.name} ({asset.manufacturer} {asset.model})',
        )


# ── Next Asset Tag Preview ───────────────────────────────────────────────────

class NextAssetTagView(APIView):
    """GET /api/v1/assets/next-tag/?category=it — Return predicted next sequential asset ID."""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def get(self, request):
        category = request.query_params.get('category', 'it')
        next_tag = generate_next_asset_tag(category)
        return Response({
            'category': category,
            'next_tag': next_tag,
        })


def find_asset_by_lookup(lookup, qs=None):
    """
    Ultra-resilient asset resolver.
    Matches:
    1. Numeric ID: '1', '42'
    2. Exact asset_tag: 'ARCO-IT-0001', 'ARCO-AD-0002'
    3. Short tag / tag variations: 'IT-01', 'IT-1', 'AD-01', 'ARCO-IT-01', 'ARCO-IT-001'
    4. Serial number: 'SN123456789'
    5. Cleaned URL/QR payload or suffix digits
    """
    if qs is None:
        qs = Asset.objects.all()

    if lookup is None:
        return None

    lookup_str = str(lookup).strip()
    if not lookup_str:
        return None

    # 1. Numeric ID
    if lookup_str.isdigit():
        obj = qs.filter(pk=int(lookup_str)).first()
        if obj:
            return obj

    # 2. Exact asset_tag (case-insensitive)
    obj = qs.filter(asset_tag__iexact=lookup_str).first()
    if obj:
        return obj

    # 3. Exact serial_number
    obj = qs.filter(serial_number__iexact=lookup_str).first()
    if obj:
        return obj

    # 4. Strip URL prefix if present in lookup_str
    cleaned = re.sub(r'^(https?://[^/]+/assets/|/assets/|\?tag=)', '', lookup_str, flags=re.IGNORECASE).strip()

    # Match IT patterns (e.g. IT-01, IT-1, ARCO-IT-01, ARCO-IT-001, ARCO-IT-0001)
    match_it = re.match(r'^(?:ARCO[-_])?IT[-_]?(\d+)$', cleaned, re.IGNORECASE)
    if match_it:
        num = int(match_it.group(1))
        candidates = [
            f"ARCO-IT-{num:04d}",
            f"ARCO-IT-{num:03d}",
            f"ARCO-IT-{num:02d}",
            f"ARCO-IT-{num}",
            f"IT-{num:02d}",
            f"IT-{num}",
        ]
        for candidate in candidates:
            obj = qs.filter(asset_tag__iexact=candidate).first()
            if obj:
                return obj
        obj = qs.filter(category='it', asset_tag__iendswith=f"-{num:04d}").first()
        if obj:
            return obj
        obj = qs.filter(category='it', asset_tag__iendswith=f"-{num:03d}").first()
        if obj:
            return obj
        obj = qs.filter(category='it', asset_tag__iendswith=f"-{num:02d}").first()
        if obj:
            return obj

    # Match Physical category patterns (e.g. LAP-001, LAP-1, MON-001, MON-1, KEY-001, MOU-001, HP-001, HDMI-001)
    match_cat = re.match(r'^(?:ARCO[-_])?([A-Z]+)[-_]?(\d+)$', cleaned, re.IGNORECASE)
    if match_cat:
        pfx = match_cat.group(1).upper()
        num = int(match_cat.group(2))
        candidates = [
            f"{pfx}-{num:03d}",
            f"{pfx}-{num:04d}",
            f"{pfx}-{num:02d}",
            f"{pfx}-{num}",
            f"ARCO-{pfx}-{num:03d}",
            f"ARCO-{pfx}-{num:04d}",
        ]
        for candidate in candidates:
            obj = qs.filter(asset_tag__iexact=candidate).first()
            if obj:
                return obj
        obj = qs.filter(asset_tag__istartswith=f"{pfx}-", asset_tag__iendswith=f"-{num:03d}").first()
        if obj:
            return obj

    # 5. Extract trailing digits and try matching by suffix
    digits = re.findall(r'\d+', cleaned)
    if digits:
        num = int(digits[-1])
        obj = qs.filter(asset_tag__iendswith=f"-{num:04d}").first()
        if obj:
            return obj
        obj = qs.filter(asset_tag__iendswith=f"-{num:03d}").first()
        if obj:
            return obj
        obj = qs.filter(asset_tag__iendswith=f"-{num:02d}").first()
        if obj:
            return obj

    # 6. Fallback: Substring search in asset_tag
    obj = qs.filter(asset_tag__icontains=cleaned).first()
    if obj:
        return obj

    return None


# ── Asset Detail & Update (By numeric ID or Asset Tag) ────────────────────────

class AssetDetailView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/v1/assets/{id_or_tag}/ — Asset detail (Lookup by numeric ID, tag, short code, or SN)
    PATCH /api/v1/assets/{id_or_tag}/ — Update asset (IT Admin & Super Admin only)
    """
    queryset = Asset.objects.select_related(
        'asset_type',
        'assigned_to',
        'assigned_to__department',
    ).prefetch_related(
        'assignment_history__employee',
        'assignment_history__performed_by',
        'tickets__requester',
    )

    def get_object(self):
        lookup = self.kwargs.get('pk') or self.kwargs.get('lookup')
        qs = self.filter_queryset(self.get_queryset())
        
        obj = find_asset_by_lookup(lookup, qs=qs)
                
        if not obj:
            raise Http404(f"No Asset found matching '{lookup}'.")
            
        self.check_object_permissions(self.request, obj)
        return obj

    def get_serializer_class(self):
        if self.request.method in ['PATCH', 'PUT']:
            return AssetCreateUpdateSerializer
        return AssetDetailSerializer

    def get_permissions(self):
        if self.request.method in ['PATCH', 'PUT']:
            return [IsAuthenticated(), IsITAdminOrAbove()]
        return [IsAuthenticated()]

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        if request.user.role == Role.EMPLOYEE:
            if obj.assigned_to and obj.assigned_to.user_id and obj.assigned_to.user_id != request.user.id:
                raise PermissionDenied("You do not have permission to view details for this asset.")

    def perform_update(self, serializer):
        asset = serializer.save()
        logger.info("Asset updated: %s by %s", asset.asset_tag, self.request.user.email)
        record_audit(
            actor=self.request.user,
            action='Asset Updated',
            target_type='Asset',
            target_id=asset.asset_tag,
            description=f'Updated details for asset {asset.asset_tag}',
        )


# ── Asset Label PDF Generator ────────────────────────────────────────────────

class AssetLabelPDFView(APIView):
    """GET /api/v1/assets/labels/pdf/?ids=1,2,3 or ?id=1 or ?tag=ARCO-IT-0001 — Download 60x25mm printable label PDF."""
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        ids_param = request.query_params.get('ids')
        id_param = request.query_params.get('id')
        tag_param = request.query_params.get('tag')
        single_mode = request.query_params.get('single', '').lower() in ['true', '1']

        qs = Asset.objects.select_related('asset_type').all()
        if ids_param:
            id_list = [int(i.strip()) for i in ids_param.split(',') if i.strip().isdigit()]
            assets = list(qs.filter(id__in=id_list))
        elif id_param and id_param.isdigit():
            assets = list(qs.filter(id=int(id_param)))
        elif tag_param:
            assets = list(qs.filter(asset_tag__iexact=tag_param.strip()))
        else:
            assets = list(qs[:30])

        if not assets:
            return Response({'detail': 'No matching assets found for label generation.'}, status=status.HTTP_404_NOT_FOUND)

        base_url = request.build_absolute_uri('/')[:-1]
        theme_param = request.query_params.get('theme', 'auto').lower()
        layout_param = request.query_params.get('layout', 'sheet').lower()
        tag_format_param = request.query_params.get('tag_format', request.query_params.get('tagFormat', 'short')).lower()

        if len(assets) == 1 and (single_mode or layout_param == 'single'):
            pdf_bytes = generate_single_label_pdf(
                assets[0],
                base_url=base_url,
                theme=theme_param,
                tag_format=tag_format_param,
            )
            filename = f"label_{assets[0].asset_tag}.pdf"
        else:
            pdf_bytes = generate_sheet_labels_pdf(
                assets,
                base_url=base_url,
                theme=theme_param,
                layout=layout_param,
                tag_format=tag_format_param,
            )
            theme_slug = f"_{theme_param}" if theme_param in ['it', 'admin'] else ""
            filename = f"asset_labels{theme_slug}_{len(assets)}_items.pdf"

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response


# ── Asset QR Verification ────────────────────────────────────────────────────

class AssetQRVerifyView(APIView):
    """GET /api/v1/assets/<lookup>/verify/ — Verify QR mapping and return verification payload."""
    permission_classes = [IsAuthenticated]

    def get(self, request, lookup):
        obj = find_asset_by_lookup(lookup)

        if not obj:
            return Response({'is_valid': False, 'detail': f'Asset not found matching "{lookup}".'}, status=status.HTTP_404_NOT_FOUND)

        base_url = request.build_absolute_uri('/')[:-1]
        expected_url = f"{base_url}/assets/{obj.asset_tag}"

        return Response({
            'is_valid': True,
            'asset_id': obj.id,
            'asset_tag': obj.asset_tag,
            'category': obj.category,
            'category_display': obj.get_category_display(),
            'name': obj.name,
            'status': obj.status,
            'condition': obj.condition,
            'qr_code_url': obj.qr_code_url,
            'full_qr_url': expected_url,
            'barcode_value': obj.asset_tag,
            'message': f'QR Code accurately maps to {obj.asset_tag} ({obj.name}).',
        })


# ── Asset QR / Label Data Export (For External Designers & Vendors) ──────────

class AssetExportQRDataView(APIView):
    """
    GET / POST /api/v1/assets/export-qr-data/
    Export structured dataset for external label designers (Figma, Illustrator, BarTender, Zebra Designer).
    Returns CSV (with UTF-8 BOM, default), Excel (.xlsx), or JSON.
    Fields exported:
    - Asset ID
    - QR Value (full stable deep-link URL)
    - Relative QR Path
    - Asset Name
    - Asset Type
    - Category
    - Manufacturer
    - Model
    - Serial Number
    Strictly excludes sensitive employee/financial details.
    """
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def perform_content_negotiation(self, request, force=False):
        from rest_framework.renderers import JSONRenderer
        return (JSONRenderer(), 'application/json')

    def get(self, request):
        return self._handle_export(request)

    def post(self, request):
        return self._handle_export(request)

    def _handle_export(self, request):
        ids_param = request.query_params.get('ids')
        if not ids_param and request.data and isinstance(request.data, dict):
            ids_param = request.data.get('ids')

        qs = Asset.objects.select_related('asset_type').all()

        if ids_param:
            if isinstance(ids_param, list):
                id_list = [int(i) for i in ids_param if str(i).isdigit()]
            else:
                id_list = [int(i.strip()) for i in str(ids_param).split(',') if i.strip().isdigit()]
            assets = list(qs.filter(id__in=id_list).order_by('asset_tag'))
        else:
            search = request.query_params.get('search')
            category = request.query_params.get('category')
            status_param = request.query_params.get('status')
            asset_type = request.query_params.get('asset_type')

            if search:
                qs = qs.filter(
                    Q(asset_tag__icontains=search) |
                    Q(name__icontains=search) |
                    Q(serial_number__icontains=search) |
                    Q(manufacturer__icontains=search) |
                    Q(model__icontains=search)
                )
            if category:
                qs = qs.filter(category=category)
            if status_param:
                qs = qs.filter(status=status_param)
            if asset_type:
                qs = qs.filter(asset_type_id=asset_type)

            assets = list(qs.order_by('asset_tag'))

        if not assets:
            return Response({'detail': 'No matching assets found for QR data export.'}, status=status.HTTP_404_NOT_FOUND)

        base_url = request.build_absolute_uri('/')[:-1]
        export_format = (request.query_params.get('export_type') or request.query_params.get('format') or 'csv').lower()

        # Audit logging
        record_audit(
            actor=request.user,
            action='Asset QR Data Exported',
            target_type='Asset',
            target_id=f'{len(assets)}_items',
            description=f'Exported QR label mapping data for {len(assets)} assets ({export_format.upper()} format).',
        )

        if export_format in ['xlsx', 'excel']:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = 'QR Label Mapping'

            headers = [
                'Asset ID',
                'QR Value',
                'Relative QR Path',
                'Asset Name',
                'Asset Type',
                'Category',
                'Manufacturer',
                'Model',
                'Serial Number',
            ]
            ws.append(headers)

            header_fill = PatternFill(start_color='1E3A8A', end_color='1E3A8A', fill_type='solid')
            header_font = Font(name='Segoe UI', size=11, bold=True, color='FFFFFF')

            for col_idx, cell in enumerate(ws[1], 1):
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal='left', vertical='center')

            for row_idx, asset in enumerate(assets, start=2):
                qr_full = f"{base_url}/assets/{asset.asset_tag}"
                row_data = [
                    asset.asset_tag,
                    qr_full,
                    f"/assets/{asset.asset_tag}",
                    asset.name,
                    asset.asset_type.name if asset.asset_type else '',
                    asset.get_category_display(),
                    asset.manufacturer or '',
                    asset.model or '',
                    asset.serial_number or '',
                ]
                ws.append(row_data)

            for col in ws.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

            out = io.BytesIO()
            wb.save(out)
            out.seek(0)

            filename = f"arco_qr_label_data_{timezone.now().strftime('%Y%m%d')}.xlsx"
            response = HttpResponse(
                out.getvalue(),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response

        elif export_format == 'json':
            data = []
            for asset in assets:
                data.append({
                    'asset_id': asset.asset_tag,
                    'qr_value': f"{base_url}/assets/{asset.asset_tag}",
                    'relative_qr_path': f"/assets/{asset.asset_tag}",
                    'asset_name': asset.name,
                    'asset_type': asset.asset_type.name if asset.asset_type else '',
                    'category': asset.get_category_display(),
                    'manufacturer': asset.manufacturer or '',
                    'model': asset.model or '',
                    'serial_number': asset.serial_number or '',
                })
            return Response(data)

        else:
            # Standard CSV with UTF-8 BOM for flawless Excel & BarTender compatibility
            out = io.StringIO()
            out.write('\ufeff')
            writer = csv.writer(out)
            writer.writerow([
                'Asset ID',
                'QR Value',
                'Relative QR Path',
                'Asset Name',
                'Asset Type',
                'Category',
                'Manufacturer',
                'Model',
                'Serial Number',
            ])
            for asset in assets:
                writer.writerow([
                    asset.asset_tag,
                    f"{base_url}/assets/{asset.asset_tag}",
                    f"/assets/{asset.asset_tag}",
                    asset.name,
                    asset.asset_type.name if asset.asset_type else '',
                    asset.get_category_display(),
                    asset.manufacturer or '',
                    asset.model or '',
                    asset.serial_number or '',
                ])

            filename = f"arco_qr_label_data_{timezone.now().strftime('%Y%m%d')}.csv"
            response = HttpResponse(out.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response



def _get_asset_by_lookup(lookup, select_related=None, prefetch_related=None):
    if lookup is None:
        return None
    lookup_str = str(lookup).strip()
    qs = Asset.objects.all()
    if select_related:
        qs = qs.select_related(*select_related)
    if prefetch_related:
        qs = qs.prefetch_related(*prefetch_related)
        
    if lookup_str.isdigit():
        asset = qs.filter(pk=int(lookup_str)).first()
        if asset:
            return asset
    return qs.filter(asset_tag__iexact=lookup_str).first()


# ── Asset Assignment ──────────────────────────────────────────────────────────

class AssetAssignView(APIView):
    """POST /api/v1/assets/{id_or_tag}/assign/ — Assign asset to employee (IT Admin only)."""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(lookup_val, select_related=['assigned_to'])
        if not asset:
            return Response({'detail': 'Asset not found.'}, status=status.HTTP_404_NOT_FOUND)

        if asset.status in [AssetStatus.RETIRED, AssetStatus.DISPOSED, AssetStatus.LOST]:
            return Response(
                {'detail': f'Cannot assign an asset with status: {asset.get_status_display()}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if asset.assigned_to is not None:
            return Response(
                {'detail': f'Asset is already assigned to {asset.assigned_to.full_name}. Please return or reassign it.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AssetAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        employee = Employee.objects.get(pk=serializer.validated_data['employee_id'])
        condition = serializer.validated_data.get('condition') or asset.condition
        accessories = serializer.validated_data.get('accessories', {})
        reason = serializer.validated_data.get('reason', 'initial_issue')
        notes = serializer.validated_data.get('notes', '')

        with transaction.atomic():
            asset.assigned_to = employee
            asset.assigned_date = timezone.now().date()
            asset.status = AssetStatus.ASSIGNED
            asset.condition = condition
            asset.accessories_issued = accessories
            asset.acknowledgement_status = AssetAcknowledgementStatus.PENDING
            asset.is_acknowledged = False
            asset.acknowledged_at = None
            asset.acknowledgement_condition = ''
            asset.acknowledgement_notes = ''
            asset.save(update_fields=[
                'assigned_to', 'assigned_date', 'status', 'condition',
                'accessories_issued', 'acknowledgement_status', 'is_acknowledged',
                'acknowledged_at', 'acknowledgement_condition', 'acknowledgement_notes', 'updated_at'
            ])

            # Record assignment history
            AssetAssignmentHistory.objects.create(
                asset=asset,
                employee=employee,
                action='assigned',
                assigned_date=timezone.now(),
                condition_on_assignment=condition,
                accessories_issued=accessories,
                reason=reason,
                notes=notes,
                performed_by=request.user,
            )

            # Record Audit Log
            record_audit(
                actor=request.user,
                action='Asset Assigned',
                target_type='Asset',
                target_id=asset.asset_tag,
                description=f'Assigned {asset.asset_tag} to {employee.full_name} ({employee.employee_id})',
            )

        # Notify Employee (if user account linked)
        if employee.user:
            create_notification(
                recipient=employee.user,
                title=f'Asset Assigned: {asset.asset_tag}',
                message=f'{asset.name} ({asset.manufacturer} {asset.model}) has been assigned to you. Please review and acknowledge in My Assets.',
            )

        logger.info("Asset %s assigned to %s by %s", asset.asset_tag, employee.full_name, request.user.email)
        return Response(AssetDetailSerializer(asset).data, status=status.HTTP_200_OK)


# ── Asset Return ──────────────────────────────────────────────────────────────

class AssetReturnView(APIView):
    """POST /api/v1/assets/{id_or_tag}/return/ — Return asset from employee (IT Admin only)."""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(lookup_val, select_related=['assigned_to'])
        if not asset:
            return Response({'detail': 'Asset not found.'}, status=status.HTTP_404_NOT_FOUND)

        if not asset.assigned_to:
            return Response(
                {'detail': 'Asset is not currently assigned to any employee.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AssetReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        old_employee = asset.assigned_to
        condition = serializer.validated_data['condition']
        dest_status = serializer.validated_data.get('destination_status', AssetStatus.AVAILABLE)
        accessories_returned = serializer.validated_data.get('accessories_returned', {})
        notes = serializer.validated_data.get('notes', '')

        with transaction.atomic():
            # Update latest open assignment history record
            last_hist = (
                AssetAssignmentHistory.objects.filter(asset=asset, employee=old_employee, return_date__isnull=True)
                .order_by('-created_at')
                .first()
            )
            if last_hist:
                last_hist.return_date = timezone.now()
                last_hist.condition_on_return = condition
                last_hist.accessories_returned = accessories_returned
                if notes:
                    last_hist.notes = f'{last_hist.notes}\nReturn notes: {notes}'.strip()
                last_hist.save()
            else:
                # Fallback entry
                AssetAssignmentHistory.objects.create(
                    asset=asset,
                    employee=old_employee,
                    action='returned',
                    return_date=timezone.now(),
                    condition_on_return=condition,
                    accessories_returned=accessories_returned,
                    notes=notes,
                    performed_by=request.user,
                )

            asset.assigned_to = None
            asset.assigned_date = None
            asset.status = dest_status
            asset.condition = condition
            asset.accessories_issued = {}
            asset.acknowledgement_status = AssetAcknowledgementStatus.RETURNED
            asset.is_acknowledged = False
            asset.save(update_fields=[
                'assigned_to', 'assigned_date', 'status', 'condition',
                'accessories_issued', 'acknowledgement_status', 'is_acknowledged', 'updated_at'
            ])

            # Record Audit Log
            record_audit(
                actor=request.user,
                action='Asset Returned',
                target_type='Asset',
                target_id=asset.asset_tag,
                description=f'Returned from {old_employee.full_name}. Condition: {condition}. Status: {dest_status}.',
            )

        logger.info("Asset %s returned from %s by %s", asset.asset_tag, old_employee.full_name, request.user.email)
        return Response(AssetDetailSerializer(asset).data, status=status.HTTP_200_OK)


# ── Asset Reassignment / Redistribution ──────────────────────────────────────

class AssetReassignView(APIView):
    """
    POST /api/v1/assets/{id_or_tag}/reassign/
    Atomically reassign/redistribute an asset from one employee to another.
    Closes the previous custodian's assignment history and creates a new one.
    """
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(lookup_val, select_related=['assigned_to'])
        if not asset:
            return Response({'detail': 'Asset not found.'}, status=status.HTTP_404_NOT_FOUND)

        if asset.status in [AssetStatus.RETIRED, AssetStatus.DISPOSED, AssetStatus.LOST]:
            return Response(
                {'detail': f'Cannot reassign an asset with status: {asset.get_status_display()}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AssetReassignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_employee = Employee.objects.get(pk=serializer.validated_data['new_employee_id'])
        old_employee = asset.assigned_to
        assigned_date = serializer.validated_data.get('assigned_date') or timezone.now().date()
        condition_on_return = serializer.validated_data.get('condition_on_return', AssetCondition.GOOD)
        condition_on_assignment = serializer.validated_data.get('condition_on_assignment', AssetCondition.GOOD)
        reason = serializer.validated_data.get('reason', 'redistribution')
        accessories_returned = serializer.validated_data.get('accessories_returned', {})
        accessories_issued = serializer.validated_data.get('accessories_issued', {})
        notes = serializer.validated_data.get('notes', '')

        if old_employee and old_employee.id == new_employee.id:
            return Response(
                {'detail': f'Asset is already assigned to {new_employee.full_name}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # 1. Close out previous assignment record if exists
            if old_employee:
                last_hist = (
                    AssetAssignmentHistory.objects.filter(asset=asset, employee=old_employee, return_date__isnull=True)
                    .order_by('-created_at')
                    .first()
                )
                if last_hist:
                    last_hist.return_date = timezone.now()
                    last_hist.condition_on_return = condition_on_return
                    last_hist.accessories_returned = accessories_returned
                    reassign_note = f"Reassigned to {new_employee.full_name} ({new_employee.employee_id}). Reason: {reason}."
                    if notes:
                        reassign_note += f" Notes: {notes}"
                    last_hist.notes = f"{last_hist.notes}\n{reassign_note}".strip()
                    last_hist.save()
                else:
                    AssetAssignmentHistory.objects.create(
                        asset=asset,
                        employee=old_employee,
                        action='returned',
                        return_date=timezone.now(),
                        condition_on_return=condition_on_return,
                        accessories_returned=accessories_returned,
                        notes=f"Closed on redistribution to {new_employee.full_name}. {notes}".strip(),
                        performed_by=request.user,
                    )

            # 2. Open new assignment record
            AssetAssignmentHistory.objects.create(
                asset=asset,
                employee=new_employee,
                action='transferred' if old_employee else 'assigned',
                assigned_date=timezone.now(),
                condition_on_assignment=condition_on_assignment,
                accessories_issued=accessories_issued,
                reason=reason,
                notes=f"Transferred from {old_employee.full_name if old_employee else 'Inventory'}. {notes}".strip(),
                performed_by=request.user,
            )

            # 3. Update Asset state
            asset.assigned_to = new_employee
            asset.assigned_date = assigned_date
            asset.status = AssetStatus.ASSIGNED
            asset.condition = condition_on_assignment
            asset.accessories_issued = accessories_issued
            asset.acknowledgement_status = AssetAcknowledgementStatus.PENDING
            asset.is_acknowledged = False
            asset.acknowledged_at = None
            asset.acknowledgement_condition = ''
            asset.acknowledgement_notes = ''
            asset.save(update_fields=[
                'assigned_to', 'assigned_date', 'status', 'condition',
                'accessories_issued', 'acknowledgement_status', 'is_acknowledged',
                'acknowledged_at', 'acknowledgement_condition', 'acknowledgement_notes', 'updated_at'
            ])

            # 4. Audit Log
            old_name = old_employee.full_name if old_employee else 'Inventory'
            record_audit(
                actor=request.user,
                action='Asset Reassigned',
                target_type='Asset',
                target_id=asset.asset_tag,
                description=f'Reassigned {asset.asset_tag} from {old_name} to {new_employee.full_name} ({new_employee.employee_id}). Reason: {reason}.',
            )

        # 5. Notify new custodian if account exists
        if new_employee.user:
            create_notification(
                recipient=new_employee.user,
                title=f'Asset Reassigned: {asset.asset_tag}',
                message=f'{asset.name} ({asset.manufacturer} {asset.model}) has been reassigned to you. Please review and acknowledge in My Assets.',
            )

        logger.info(
            "Asset %s reassigned from %s to %s by %s",
            asset.asset_tag,
            old_employee.full_name if old_employee else 'None',
            new_employee.full_name,
            request.user.email
        )
        return Response(AssetDetailSerializer(asset).data, status=status.HTTP_200_OK)


# ── Asset Status / Condition Change ───────────────────────────────────────────

class AssetStatusChangeView(APIView):
    """POST /api/v1/assets/{id_or_tag}/status/ — Update asset status or retire/dispose (IT Admin only)."""
    permission_classes = [IsAuthenticated, IsITAdminOrAbove]

    def post(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(lookup_val)
        if not asset:
            return Response({'detail': 'Asset not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = AssetStatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data['status']
        new_condition = serializer.validated_data.get('condition')
        notes = serializer.validated_data.get('notes', '')

        old_status = asset.status
        asset.status = new_status
        if new_condition:
            asset.condition = new_condition

        # If retired or disposed, auto unassign if assigned
        if new_status in [AssetStatus.RETIRED, AssetStatus.DISPOSED]:
            asset.assigned_to = None
            asset.assigned_date = None

        asset.save()

        # Record Activity
        AssetActivityLog.objects.create(
            asset=asset,
            action=f'Status changed: {old_status} → {new_status}',
            actor=request.user,
            details=notes,
        )

        # Record Audit Log
        record_audit(
            actor=request.user,
            action='Asset Status Changed',
            target_type='Asset',
            target_id=asset.asset_tag,
            description=f'Status changed from {old_status} to {new_status}. {notes}'.strip(),
        )

        return Response(AssetDetailSerializer(asset).data, status=status.HTTP_200_OK)


# ── Employee Portal: My Assets ────────────────────────────────────────────────

class MyAssetsListView(generics.ListAPIView):
    """GET /api/v1/assets/my/ — List assets assigned to the authenticated employee."""
    serializer_class = MyAssetSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        # Find employee profile linked to user
        try:
            employee = user.employee_profile
        except Employee.DoesNotExist:
            # Fallback matching by email
            employee = Employee.objects.filter(email=user.email).first()

        if not employee:
            return Asset.objects.none()

        return Asset.objects.filter(assigned_to=employee).select_related('asset_type')


class AssetAcknowledgeView(APIView):
    """
    POST /api/v1/assets/{id_or_tag}/acknowledge/
    Employee or Admin acknowledges asset receipt or reports an issue.
    Payload: { condition?: string, notes?: string, report_issue?: boolean }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(lookup_val, select_related=['assigned_to', 'assigned_to__user'])
        if not asset:
            return Response({'detail': 'Asset not found.'}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        is_admin = user.role in [Role.IT_ADMIN, Role.SUPER_ADMIN]
        is_assigned_employee = bool(asset.assigned_to and (asset.assigned_to.user == user or asset.assigned_to.email == user.email))
        if not is_assigned_employee and not is_admin:
            raise PermissionDenied('This asset is not assigned to you.')

        condition = request.data.get('condition', '').strip() or asset.condition
        notes = request.data.get('notes', '').strip()
        report_issue = bool(request.data.get('report_issue', False))

        if report_issue:
            asset.acknowledgement_status = AssetAcknowledgementStatus.ISSUE_REPORTED
            asset.acknowledgement_condition = condition
            asset.acknowledgement_notes = notes
            if condition:
                asset.condition = condition
            asset.save(update_fields=['acknowledgement_status', 'acknowledgement_condition', 'acknowledgement_notes', 'condition', 'updated_at'])

            action_name = 'Asset Issue Reported'
            action_desc = f'{user.full_name} reported an issue for {asset.asset_tag} ({asset.name}). Condition: {condition}. Comment: {notes or "None"}'
            notif_title = f'Issue Reported: {asset.asset_tag}'
            notif_msg = f'{user.full_name} reported an issue on asset {asset.asset_tag}: {notes or "Please inspect device."}'
        else:
            asset.acknowledgement_status = AssetAcknowledgementStatus.ACKNOWLEDGED
            asset.is_acknowledged = True
            asset.acknowledged_at = timezone.now()
            asset.acknowledgement_condition = condition
            asset.acknowledgement_notes = notes
            if condition:
                asset.condition = condition
            asset.save(update_fields=['acknowledgement_status', 'is_acknowledged', 'acknowledged_at', 'acknowledgement_condition', 'acknowledgement_notes', 'condition', 'updated_at'])

            action_name = 'Asset Acknowledged'
            action_desc = f'{user.full_name} acknowledged receipt of {asset.asset_tag} (Condition: {condition}).'
            notif_title = f'Asset Acknowledged: {asset.asset_tag}'
            notif_msg = f'Employee {user.full_name} acknowledged receipt of {asset.asset_tag} ({asset.name}).'

        record_audit(
            actor=user,
            action=action_name,
            target_type='Asset',
            target_id=asset.asset_tag,
            description=action_desc,
        )

        # Notify IT Administrators
        try:
            from apps.accounts.models import User
            it_admins = User.objects.filter(role__in=[Role.IT_ADMIN, Role.SUPER_ADMIN], is_active=True)
            for admin_user in it_admins:
                if admin_user != user:
                    create_notification(
                        recipient=admin_user,
                        title=notif_title,
                        message=notif_msg,
                    )
        except Exception as e:
            logger.warning("Could not send asset acknowledgement notifications: %s", e)

        return Response({
            'success': True,
            'acknowledgement_status': asset.acknowledgement_status,
            'is_acknowledged': asset.is_acknowledged,
            'acknowledged_at': asset.acknowledged_at.isoformat() if asset.acknowledged_at else None,
            'condition': asset.condition,
            'notes': asset.acknowledgement_notes,
        })




# ── Dashboard & Summary Statistics ────────────────────────────────────────────

class AssetStatsView(APIView):
    """GET /api/v1/assets/stats/ — High-level asset metrics for IT Dashboards."""
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        today = timezone.now().date()
        total_count = Asset.objects.count()
        assigned_count = Asset.objects.filter(status=AssetStatus.ASSIGNED).count()
        available_count = Asset.objects.filter(status=AssetStatus.AVAILABLE).count()
        repair_count = Asset.objects.filter(status=AssetStatus.IN_REPAIR).count()
        retired_disposed = Asset.objects.filter(status__in=[AssetStatus.RETIRED, AssetStatus.DISPOSED]).count()

        expiring_soon = Asset.objects.filter(
            warranty_end_date__gte=today,
            warranty_end_date__lte=today + timedelta(days=30),
        ).count()
        expired = Asset.objects.filter(warranty_end_date__lt=today).count()

        return Response({
            'total_assets': total_count,
            'assigned': assigned_count,
            'available': available_count,
            'in_repair': repair_count,
            'retired_or_disposed': retired_disposed,
            'expiring_soon': expiring_soon,
            'expired': expired,
        })


# ── Asset Reports & Document Exports (Phase 9A) ──────────────────────────────

class AssetReportsSummaryView(APIView):
    """
    GET /api/v1/assets/reports/summary/ — Aggregated portfolio metrics & charts data.
    """
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        data = get_asset_reports_summary()
        return Response(data)


class AssetReportsDataView(generics.ListAPIView):
    """
    GET /api/v1/assets/reports/data/ — Filtered tabular report data for UI preview.
    """
    serializer_class = AssetListSerializer
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get_queryset(self):
        return get_asset_report_queryset(self.request.query_params)


class AssetExportExcelView(APIView):
    """
    GET /api/v1/assets/reports/export/excel/ — Stream formatted .xlsx workbook.
    """
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        qs = get_asset_report_queryset(request.query_params)
        report_type = request.query_params.get('report_type', 'master_inventory')
        filters_meta = request.query_params.get('filters_meta', '')
        user_name = request.user.full_name or request.user.email

        stream = generate_asset_excel_report(
            qs,
            report_type=report_type,
            filters_meta=filters_meta,
            generated_by=user_name,
        )

        record_audit(
            actor=request.user,
            action='Asset Report Exported - Excel',
            target_type='AssetReport',
            target_id=report_type,
            description=f'Exported {report_type} report to Excel ({qs.count()} records)',
        )

        filename = f"ARCO_Asset_Report_{report_type}_{timezone.now().strftime('%Y%m%d_%H%M')}.xlsx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response


class AssetExportWordView(APIView):
    """
    GET /api/v1/assets/reports/export/word/ — Stream executive .docx report document.
    """
    permission_classes = [IsAuthenticated, IsITSupportOrAbove]

    def get(self, request):
        qs = get_asset_report_queryset(request.query_params)
        report_type = request.query_params.get('report_type', 'master_inventory')
        filters_meta = request.query_params.get('filters_meta', '')
        user_name = request.user.full_name or request.user.email

        stream = generate_asset_word_report(
            qs,
            report_type=report_type,
            filters_meta=filters_meta,
            generated_by=user_name,
        )

        record_audit(
            actor=request.user,
            action='Asset Report Exported - Word',
            target_type='AssetReport',
            target_id=report_type,
            description=f'Exported {report_type} report to Word ({qs.count()} records)',
        )

        filename = f"ARCO_Asset_Report_{report_type}_{timezone.now().strftime('%Y%m%d_%H%M')}.docx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response


class AssetHandoverDocView(APIView):
    """
    GET /api/v1/assets/{id_or_tag}/handover-doc/ — Stream official IT Equipment Handover Slip (.docx).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None, lookup=None):
        lookup_val = lookup or pk
        asset = _get_asset_by_lookup(
            lookup_val,
            select_related=['asset_type', 'assigned_to', 'assigned_to__department', 'assigned_to__user'],
        )
        if not asset:
            raise Http404("Asset not found.")

        # Scoping: normal employee / HR can only access handover slip for their own assigned asset
        if request.user.role in [Role.EMPLOYEE, Role.HR]:
            if not asset.assigned_to or asset.assigned_to.user != request.user:
                raise PermissionDenied('Permission denied to view this asset handover document.')

        user_name = request.user.full_name or request.user.email
        stream = generate_asset_handover_slip(asset, generated_by=user_name)

        record_audit(
            actor=request.user,
            action='Asset Handover Form Generated',
            target_type='Asset',
            target_id=asset.asset_tag,
            description=f'Generated handover agreement form for {asset.asset_tag}',
        )

        filename = f"Handover_Slip_{asset.asset_tag}_{timezone.now().strftime('%Y%m%d')}.docx"
        response = HttpResponse(
            stream.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return response

