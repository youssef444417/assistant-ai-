"""

Pydantic schemas for structured proposal AI output and API requests.

"""



from __future__ import annotations



from datetime import UTC, datetime

from typing import Any



from pydantic import BaseModel, Field





class HardwareRecommendation(BaseModel):

    """Recommended hardware item with selection rationale."""



    category: str = Field(..., description="Hardware category (Firewalls, Switches, etc.)")

    product: str = Field(..., description="Recommended product or model")

    rationale: str = Field(..., description="Why this product was selected")





class TechnicalEquipmentItem(BaseModel):

    """Single row in the Technical Recommendations equipment table."""



    category: str = Field(..., description="Equipment category")

    recommended_product: str = Field(..., description="Recommended vendor model")

    qty: str | int = Field(default="1", description="Quantity required")

    justification: str = Field(..., description="Technical justification for this selection")





class TechnicalAlternativeItem(BaseModel):

    """Primary vs alternative platform comparison row."""



    primary: str = Field(..., description="Primary recommended product")

    alternative: str = Field(..., description="Alternative enterprise option")

    reason: str = Field(..., description="When/why the alternative is suitable")





class TechnicalRecommendations(BaseModel):

    """Intelligent technical recommendations sized to project requirements."""



    equipment: list[TechnicalEquipmentItem] = Field(

        default_factory=list,

        description="Sized equipment recommendations with quantities",

    )

    recommendation_rationale: str = Field(

        ...,

        description="Narrative explaining capacity, scalability, redundancy, security, maintenance",

    )

    alternatives: list[TechnicalAlternativeItem] = Field(

        default_factory=list,

        description="Primary vs alternative platform options",

    )





class PresalesAnalysis(BaseModel):

    """Internal presales requirement extraction driving proposal consistency."""



    project_type: str = Field(default="To Be Confirmed", description="Inferred project type")

    employees: int | str = Field(default="To Be Confirmed", description="Estimated user count")

    branches: int | str = Field(default="To Be Confirmed", description="Number of sites or branches")

    bandwidth: str = Field(default="To Be Confirmed", description="Internet bandwidth requirement")

    wifi_required: bool = Field(default=False)

    vpn_required: bool = Field(default=False)

    firewall_required: bool = Field(default=False)

    active_directory: bool = Field(default=False)

    voip: bool = Field(default=False)

    redundancy: bool = Field(default=False)

    cloud: bool = Field(default=False)

    monitoring: bool = Field(default=False)

    estimated_growth: str = Field(default="To Be Confirmed")





class BillOfMaterialsItem(BaseModel):

    """Single row in the Bill of Materials table."""



    item: str = Field(..., description="Equipment or service item")

    model: str = Field(..., description="Model or SKU")

    qty: str | int = Field(default="1", description="Quantity")

    unit: str = Field(default="unit", description="Unit of measure")

    notes: str = Field(default="", description="Sizing or scope notes")





class StructuredProposal(BaseModel):

    """Enterprise Prologic technical offer returned by the AI layer."""



    title: str = Field(default="Technical Proposal", description="Proposal title")

    client: str = Field(default="Client", description="Client name")

    date: str = Field(default="", description="Proposal date (ISO or human-readable)")

    version: str = Field(default="1.0", description="Document version")



    presales_analysis: PresalesAnalysis | dict[str, Any] = Field(

        ...,

        description="Internal requirement extraction (project type, scale, feature flags)",

    )

    project_classification: str = Field(

        ...,

        description="Small | Medium | Large | Enterprise | To Be Confirmed",

    )

    sizing_confidence: str = Field(

        default="LOW",

        description="HIGH | MEDIUM | LOW — gates BOM depth and hardware specificity",

    )

    missing_sizing_fields: list[str] = Field(

        default_factory=list,

        description="Critical sizing fields still required from client",

    )

    preliminary_recommendations: bool = Field(

        default=True,

        description="True when exact hardware BOM requires further client discovery",

    )

    recommendation_notice: str = Field(

        default="",

        description="Explicit notice when recommendations are preliminary",

    )

    design_assumptions: str | list[str] = Field(

        ...,

        description="Design assumptions — generic only, no invented client facts",

    )

    bill_of_materials: list[BillOfMaterialsItem] | list[dict[str, Any]] = Field(

        default_factory=list,

        description="Bill of Materials aligned with technical recommendations",

    )

    project_deliverables: list[str] = Field(

        default_factory=list,

        description="Standard project deliverables",

    )

    acceptance_criteria: list[str] = Field(

        default_factory=list,

        description="Acceptance checklist criteria",

    )



    executive_summary: str = Field(..., description="Executive summary")

    client_requirements: str = Field(..., description="Client requirements")

    problem_analysis: str = Field(..., description="Current situation / problem analysis")

    objectives: str = Field(..., description="Project objectives")

    proposed_solution: str = Field(..., description="Proposed technical solution")

    network_architecture: str = Field(..., description="Network architecture overview")

    recommended_hardware: list[HardwareRecommendation] | str | list[str] = Field(

        ...,

        description="Recommended hardware with rationale",

    )

    technical_recommendations: TechnicalRecommendations | dict[str, Any] = Field(

        ...,

        description="Intelligent technical recommendations with equipment, rationale, and alternatives",

    )

    software_stack: str | list[str] = Field(..., description="Software stack")

    network_topology: str = Field(..., description="Network topology description")

    ip_addressing_strategy: str = Field(..., description="IP addressing strategy")

    vlan_design: str = Field(..., description="VLAN design")

    security_architecture: dict[str, str] | str | list[str] = Field(

        ...,

        description="Security architecture (firewall, VPN, MFA, IDS/IPS, backup, monitoring)",

    )

    implementation_methodology: str | list[str] = Field(

        ...,

        description="Implementation methodology by phase",

    )

    project_timeline: str | list[str] | list[dict[str, Any]] = Field(

        ...,

        description="Project timeline with phase durations",

    )

    testing_validation: str = Field(..., description="Testing and validation approach")

    documentation: str = Field(..., description="Documentation deliverables")

    training: str = Field(..., description="Training plan")

    maintenance_support: str = Field(..., description="Maintenance and support")

    risks: str | list[str] = Field(..., description="Risks and mitigations")

    cost_estimation: dict[str, str] | str | list[dict[str, Any]] = Field(

        ...,

        description="Structured cost estimate by category",

    )

    conclusion: str = Field(..., description="Professional closing summary")



    def to_export_dict(self) -> dict[str, Any]:

        """Convert to the flat dictionary consumed by the PDF export service."""

        data = self.model_dump()

        if not (data.get("date") or "").strip():

            data["date"] = datetime.now(UTC).strftime("%d %B %Y")

        return data





class GeneratePdfRequest(BaseModel):

    """Request body for the one-click proposal PDF generation endpoint."""



    document_text: str = Field(

        ...,

        min_length=1,

        description="Source document text used to generate the proposal",

        examples=["The client requires a secure cloud migration platform..."],

    )





class GenerateProposalRequest(BaseModel):

    """Request body for generate-and-save proposal endpoint."""



    document_text: str = Field(

        ...,

        min_length=1,

        description="Source document text used to generate the proposal",

    )





class ExportPdfRequest(BaseModel):

    """Request body for exporting an existing proposal JSON to PDF."""



    proposal: dict = Field(

        ...,

        description="Structured proposal JSON returned by the generate-proposal endpoint",

    )

    proposal_id: str | None = Field(

        default=None,

        description="Optional existing proposal UUID to update with the exported PDF",

    )





class ExportPdfResponse(BaseModel):

    """Response returned after a successful PDF export."""



    success: bool = True

    download_url: str = Field(

        ...,

        examples=["/storage/pdfs/proposal_1700000000.pdf"],

    )

    proposal_id: str | None = Field(

        default=None,

        description="UUID of the stored proposal record linked to this PDF",

    )





class GenerateProposalResponse(BaseModel):

    """Response returned after generating and saving a proposal."""



    success: bool = True

    proposal_id: str

    proposal: dict

    download_url: str





class ProposalListItem(BaseModel):

    """Summary item for proposal history lists."""

    id: str
    title: str
    client: str = Field(..., description="Client name (alias: clientName)")
    clientName: str | None = Field(default=None, description="Alias of client")
    status: str = "Draft"
    project_size: str | None = None
    projectSize: str | None = Field(default=None, description="Alias of project_size")
    complexity: str | None = None
    engineering_score: int | None = None
    engineeringScore: int | None = Field(default=None, description="Alias of engineering_score")
    readiness: str | None = None
    created_at: datetime | str
    createdAt: datetime | str | None = Field(default=None, description="Alias of created_at")
    updated_at: datetime | str | None = None
    updatedAt: datetime | str | None = Field(default=None, description="Alias of updated_at")
    has_pdf: bool = False
    engineer_id: str | None = None
    engineerId: str | None = Field(default=None, description="Alias of engineer_id")
    engineer_name: str | None = None
    engineerName: str | None = Field(default=None, description="Alias of engineer_name")
    sizing_confidence: str | None = None
    sizingConfidence: str | None = Field(default=None, description="Alias of sizing_confidence")





class ProposalListResponse(BaseModel):

    """Response for GET /proposals."""



    success: bool = True

    data: list[ProposalListItem]

    proposals: list[ProposalListItem] = Field(

        default_factory=list,

        description="Backward-compatible alias of data",

    )





class ProposalDetailResponse(BaseModel):

    """Response for GET /proposals/{id}."""

    success: bool = True
    id: str
    title: str
    client: str
    clientName: str | None = None
    status: str = "Draft"
    allowed_status_transitions: list[str] = Field(default_factory=list)
    allowedStatusTransitions: list[str] | None = Field(default=None, description="Alias of allowed_status_transitions")
    project_size: str | None = None
    projectSize: str | None = None
    complexity: str | None = None
    engineering_score: int | None = None
    engineeringScore: int | None = None
    readiness: str | None = None
    inputRequirements: str = ""
    proposal: dict
    generatedProposal: dict | None = Field(default=None, description="Alias of proposal")
    presalesValidation: dict[str, Any] | None = None
    pdf_path: str | None = None
    pdfPath: str | None = None
    download_url: str | None = None
    engineer_id: str | None = None
    engineerId: str | None = None
    engineer_name: str | None = None
    engineerName: str | None = None
    createdBy: str | None = None
    created_at: datetime | str
    createdAt: datetime | str | None = None
    updated_at: datetime | str | None = None
    updatedAt: datetime | str | None = None


class UpdateProposalRequest(BaseModel):
    """Request body for updating a stored proposal."""

    proposal: dict | None = None
    status: str | None = None
    title: str | None = None
    client: str | None = None


class UpdateProposalResponse(BaseModel):
    """Response returned after updating a stored proposal."""

    success: bool = True
    proposal: ProposalDetailResponse


class PatchProposalStatusRequest(BaseModel):
    """Request body for PATCH /proposals/{id}/status."""

    status: str = Field(..., description="Draft | Under Review | Approved | Sent to Client | Archived")


class PatchProposalStatusResponse(BaseModel):
    """Response returned after updating proposal workflow status."""

    success: bool = True
    proposal: ProposalDetailResponse


class DeleteProposalResponse(BaseModel):

    """Response for DELETE /proposals/{id}."""

    success: bool = True
    id: str
    message: str = "Proposal deleted successfully."

