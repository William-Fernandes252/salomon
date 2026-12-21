"""FastAPI routes for FII Relatório Gerencial audits and Workspace-scoped Private Documents."""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from salomon_api.services.fii_audit_service import (
    AuditNotFoundError,
    ExtractionNotConfiguredError,
    FIIAuditService,
    InvalidPDFUploadError,
)
from salomon_core.fii import FIIMonthlyAuditRecord, FIIMonthlyAuditSummary
from salomon_core.ports import AuthenticatedMember, AuthProvider


class RecalculateFIIAuditRequest(BaseModel):
    """Payload for zero-token Rust recalculation using a new share price."""

    reference_share_price_brl: Decimal | None = Field(default=None, gt=Decimal("0"))


def create_fii_router(
    *,
    service: FIIAuditService,
    auth_provider: AuthProvider,
) -> APIRouter:
    """Builds the Workspace-scoped FII audit & Private Document APIRouter."""
    router = APIRouter(prefix="/api/v1", tags=["fii-audits"])

    async def get_member(
        authorization: Annotated[str | None, Header()] = None,
    ) -> AuthenticatedMember:
        return await auth_provider.authenticate(authorization)

    @router.post(
        "/fii/audits",
        response_model=FIIMonthlyAuditRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_fii_audit(
        member: Annotated[AuthenticatedMember, Depends(get_member)],
        file: Annotated[UploadFile, File(...)],
        reference_share_price_brl: Annotated[Decimal | None, Form()] = None,
        parser: Annotated[Literal["docling", "pdfplumber"] | None, Form()] = None,
        force_reextract: Annotated[bool, Form()] = False,
    ) -> FIIMonthlyAuditRecord:
        pdf_bytes = await file.read()
        file_name = file.filename or "relatorio-gerencial.pdf"
        try:
            return await service.audit_pdf(
                workspace_id=member.workspace_id,
                pdf_bytes=pdf_bytes,
                file_name=file_name,
                reference_share_price_brl=reference_share_price_brl,
                parser_name=parser,
                force_reextract=force_reextract,
            )
        except InvalidPDFUploadError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        except ExtractionNotConfiguredError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except (ValueError, KeyError, RuntimeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.get("/fii/audits", response_model=list[FIIMonthlyAuditSummary])
    async def list_fii_audits(
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> list[FIIMonthlyAuditSummary]:
        return await service.list_audits(workspace_id=member.workspace_id)

    @router.get("/fii/audits/{audit_id}", response_model=FIIMonthlyAuditRecord)
    async def get_fii_audit(
        audit_id: str,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> FIIMonthlyAuditRecord:
        try:
            return await service.get_audit(workspace_id=member.workspace_id, audit_id=audit_id)
        except AuditNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.post(
        "/fii/audits/{audit_id}/recalculate",
        response_model=FIIMonthlyAuditRecord,
    )
    async def recalculate_fii_audit(
        audit_id: str,
        payload: RecalculateFIIAuditRequest,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> FIIMonthlyAuditRecord:
        try:
            return await service.recalculate_audit(
                workspace_id=member.workspace_id,
                audit_id=audit_id,
                reference_share_price_brl=payload.reference_share_price_brl,
            )
        except AuditNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.get(
        "/documents/{document_sha256}/content",
        responses={200: {"content": {"application/pdf": {}}}},
    )
    async def get_private_document_content(
        document_sha256: str,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> Response:
        try:
            meta, content = await service.get_private_document_bytes(
                workspace_id=member.workspace_id,
                document_sha256=document_sha256,
            )
        except AuditNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

        safe_name = meta.file_name.replace('"', "")
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
        )

    return router
