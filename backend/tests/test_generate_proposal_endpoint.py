from fastapi.testclient import TestClient

from app.main import create_app

ENTERPRISE_MOCK_PROPOSAL = {
    "title": "Network Upgrade",
    "client": "Acme",
    "date": "03 July 2026",
    "version": "1.0",
    "executive_summary": "A modern upgrade plan.",
    "client_requirements": "Secure enterprise connectivity.",
    "problem_analysis": "Legacy network issues.",
    "objectives": "Improve reliability and security.",
    "proposed_solution": "Upgrade core switches.",
    "network_architecture": "Redundant core architecture.",
    "recommended_hardware": [
        {
            "category": "Firewalls",
            "product": "FortiGate 100F",
            "rationale": "NGFW with VPN and IPS for branch security.",
        }
    ],
    "technical_recommendations": {
        "equipment": [
            {
                "category": "Firewalls",
                "recommended_product": "FortiGate 100F (HA)",
                "qty": "2",
                "justification": "HA NGFW pair for 80 users and VPN remote access.",
            }
        ],
        "recommendation_rationale": "Sized for branch redundancy and secure remote connectivity.",
        "alternatives": [
            {
                "primary": "FortiGate 100F",
                "alternative": "Palo Alto PA-440",
                "reason": "Alternative NGFW depending on customer standards.",
            }
        ],
    },
    "software_stack": ["FortiOS", "Windows Server"],
    "network_topology": "Hub-and-spoke with redundant core.",
    "ip_addressing_strategy": "Private RFC1918 with structured subnets.",
    "vlan_design": "Management, users, servers, guest VLANs.",
    "security_architecture": {
        "firewall": "Perimeter NGFW",
        "vpn": "Site-to-site IPsec",
        "mfa": "Azure AD MFA",
        "ids_ips": "Inline IPS on firewall",
        "backup": "Daily incremental backups",
        "monitoring": "SNMP and SIEM integration",
    },
    "implementation_methodology": ["Phase 1: Assessment", "Phase 2: Deployment"],
    "project_timeline": [
        {"phase": "Assessment", "duration": "2 weeks", "activities": "Audit and design"},
    ],
    "testing_validation": "Acceptance testing per phase.",
    "documentation": "As-built diagrams and runbooks.",
    "training": "Admin training for IT staff.",
    "maintenance_support": "12-month support with SLA.",
    "risks": ["Change window"],
    "cost_estimation": {
        "hardware": "120,000 TND",
        "professional_services": "60,000 TND",
        "total_estimated_tnd": "180,000 TND",
    },
    "conclusion": "Prologic Tunisia is ready to deliver this upgrade.",
}


def test_generate_proposal_endpoint_returns_success(monkeypatch):
    async def fake_generate(document_text: str, **kwargs):
        return ENTERPRISE_MOCK_PROPOSAL

    monkeypatch.setattr("app.main.generate_structured_proposal", fake_generate)

    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/generate-proposal",
        json={"document_text": "A SaaS platform for inventory management."},
    )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["proposal"]["title"] == "Network Upgrade"
    assert response.json()["proposal"]["cost_estimation"]["total_estimated_tnd"] == "180,000 TND"
    assert response.json()["error"] is None


def test_generate_proposal_endpoint_returns_failure(monkeypatch):
    async def fake_generate(document_text: str, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.main.generate_structured_proposal", fake_generate)

    app = create_app()
    client = TestClient(app)

    response = client.post(
        "/generate-proposal",
        json={"document_text": "A SaaS platform for inventory management."},
    )

    assert response.status_code == 200
    assert response.json()["success"] is False
    assert response.json()["proposal"] == {}
    assert response.json()["error"] == "Invalid AI JSON output"
