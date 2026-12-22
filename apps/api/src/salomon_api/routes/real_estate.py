"""FastAPI routes for Workspace-scoped Real Estate Underwritings."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from salomon_api.services.real_estate_service import (
    RealEstateUnderwritingService,
    UnderwritingNotFoundError,
)
from salomon_core.ports import AuthenticatedMember, AuthProvider
from salomon_core.real_estate import (
    RealEstateUnderwritingPreviewResponse,
    RealEstateUnderwritingRecord,
    RealEstateUnderwritingRequest,
    RealEstateUnderwritingSummary,
)


def create_real_estate_router(
    *,
    service: RealEstateUnderwritingService,
    auth_provider: AuthProvider,
) -> APIRouter:
    """Builds the Workspace-scoped Real Estate Underwriting APIRouter."""
    router = APIRouter(prefix="/api/v1/real-estate", tags=["real-estate"])

    async def get_member(
        authorization: Annotated[str | None, Header()] = None,
    ) -> AuthenticatedMember:
        return await auth_provider.authenticate(authorization)

    @router.post(
        "/underwritings/preview",
        response_model=RealEstateUnderwritingPreviewResponse,
    )
    async def preview_underwriting(
        payload: RealEstateUnderwritingRequest,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> RealEstateUnderwritingPreviewResponse:
        try:
            return await service.preview(workspace_id=member.workspace_id, payload=payload)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.post(
        "/underwritings",
        response_model=RealEstateUnderwritingRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_underwriting(
        payload: RealEstateUnderwritingRequest,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> RealEstateUnderwritingRecord:
        try:
            return await service.create_underwriting(
                workspace_id=member.workspace_id, payload=payload
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    @router.get("/underwritings", response_model=list[RealEstateUnderwritingSummary])
    async def list_underwritings(
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> list[RealEstateUnderwritingSummary]:
        return await service.list_underwritings(workspace_id=member.workspace_id)

    @router.get("/underwritings/{underwriting_id}", response_model=RealEstateUnderwritingRecord)
    async def get_underwriting(
        underwriting_id: str,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> RealEstateUnderwritingRecord:
        try:
            return await service.get_underwriting(
                workspace_id=member.workspace_id, underwriting_id=underwriting_id
            )
        except UnderwritingNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @router.delete(
        "/underwritings/{underwriting_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response,
    )
    async def delete_underwriting(
        underwriting_id: str,
        member: Annotated[AuthenticatedMember, Depends(get_member)],
    ) -> Response:
        try:
            await service.delete_underwriting(
                workspace_id=member.workspace_id, underwriting_id=underwriting_id
            )
        except UnderwritingNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router
