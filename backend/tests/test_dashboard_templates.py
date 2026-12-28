import uuid

from tests.conftest import workbook_bytes

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _setup(client, email=None):
    email = email or f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "Str0ng-Passw0rd!x", "display_name": "T"})
    assert r.status_code == 201, r.text
    pid = client.post(f"{API}/projects", json={"name": "P"}).json()["id"]
    ds = client.post(f"{API}/projects/{pid}/data-sources", files={"file": ("s.xlsx", workbook_bytes(), XLSX)}).json()
    assert client.post(f"{API}/data-sources/{ds['id']}/process").status_code == 200
    ws = client.get(f"{API}/data-sources/{ds['id']}/worksheets").json()[0]
    cols = {c["display_name"]: c for c in client.get(f"{API}/worksheets/{ws['id']}/columns").json()}
    return pid, ws["id"], cols


def test_catalog_and_flow(client):
    assert client.get(f"{API}/dashboard-templates").status_code == 401  # anonymous
    pid, wid, cols = _setup(client)
    cat = client.get(f"{API}/dashboard-templates").json()
    assert {t["id"] for t in cat} == {"sales", "finance", "marketing", "inventory", "hr", "operations"}
    body = {"project_id": pid, "worksheet_id": wid,
            "mapping": {"revenue": cols["Revenue"]["id"], "product": cols["Product"]["id"], "date": cols["Order date"]["id"]}}
    pv = client.post(f"{API}/dashboard-templates/sales/preview", json=body)
    assert pv.status_code == 200, pv.text
    p = pv.json()
    assert any("over time" in c["title"] for c in p["charts"])
    assert any("Region" in s["reason"] or "region" in s["reason"].lower() for s in p["skipped"])  # unmapped -> reported
    r = client.post(f"{API}/dashboard-templates/sales/apply", json=body)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "draft" and d["project_id"] == pid
    # applying twice must not collide on KPI names
    assert client.post(f"{API}/dashboard-templates/sales/apply", json=body).status_code == 201


def test_validation(client):
    pid, wid, cols = _setup(client)
    base = {"project_id": pid, "worksheet_id": wid}
    u = f"{API}/dashboard-templates/sales/apply"
    assert client.post(u, json={**base, "mapping": {}}).status_code == 422  # required slots missing
    bad = {"revenue": cols["Product"]["id"], "product": cols["Product"]["id"]}  # text column for numeric slot
    assert client.post(u, json={**base, "mapping": bad}).status_code == 422
    assert client.post(u, json={**base, "mapping": {"nope": "x"}}).status_code == 422
    assert client.post(f"{API}/dashboard-templates/zzz/apply", json=base).status_code == 404


def test_other_user_is_denied(client):
    pid, wid, cols = _setup(client)
    body = {"project_id": pid, "worksheet_id": wid,
            "mapping": {"revenue": cols["Revenue"]["id"], "product": cols["Product"]["id"]}}
    client.post(f"{API}/auth/logout")
    r = client.post(f"{API}/auth/register", json={"email": f"{uuid.uuid4().hex[:8]}@example.com",
                                                   "password": "Str0ng-Passw0rd!x", "display_name": "O"})
    assert r.status_code == 201, r.text
    assert client.post(f"{API}/dashboard-templates/sales/apply", json=body).status_code in (403, 404)


def test_every_template_builds_with_all_slots(client):
    pid, wid, cols = _setup(client)
    by_kind = {"numeric": ["Revenue", "Units", "Cost"], "categorical": ["Product", "Region"], "date": ["Order date"]}
    for t in client.get(f"{API}/dashboard-templates").json():
        used: dict[str, int] = {}
        mapping = {}
        for s in t["slots"]:
            names = by_kind[s["kind"]]
            i = used.get(s["kind"], 0)
            used[s["kind"]] = i + 1
            mapping[s["key"]] = cols[names[i % len(names)]]["id"]
        r = client.post(f"{API}/dashboard-templates/{t['id']}/apply",
                        json={"project_id": pid, "worksheet_id": wid, "mapping": mapping})
        assert r.status_code == 201, (t["id"], r.text)
