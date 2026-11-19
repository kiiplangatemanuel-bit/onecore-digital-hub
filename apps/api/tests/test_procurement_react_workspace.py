from pathlib import Path


def test_react_procurement_workspace_is_mounted_and_api_backed():
    root = Path(__file__).resolve().parents[3]
    module = (root / "apps" / "web" / "src" / "routes" / "app.$module.tsx").read_text(encoding="utf-8")
    api_client = (root / "apps" / "web" / "src" / "lib" / "api.ts").read_text(encoding="utf-8")
    for endpoint in (
        "/procurement/suppliers",
        "/inventory/products",
        "/branches",
        "/procurement/orders",
        "/procurement/requisitions",
        "/procurement/goods-receipts",
        "/procurement/supplier-settlements",
        "/procurement/accounting-reconciliation",
    ):
        assert endpoint in module
    assert 'procurement: { title:"Procurement"' in module
    assert "apiRequest<unknown>" in module
    assert "VITE_ONECORE_API_URL" in api_client
    assert "getAccessToken" in module
    legacy = (root / "apps" / "api" / "app" / "web" / "procurement.html").read_text(encoding="utf-8")
    assert "onecore_access_token" in legacy
    assert "history.replaceState" in legacy



def test_supplier_csv_import_is_available_from_the_customer_workspace():
    root = Path(__file__).resolve().parents[3]
    module = (root / "apps" / "web" / "src" / "routes" / "app.$module.tsx").read_text(encoding="utf-8")
    assert "Import suppliers from CSV (validate then confirm)" in module
    assert "/procurement/suppliers/import/preview" in module
    assert "/procurement/suppliers/import" in module
    assert "file.size > 1_000_000" in module
    assert "window.confirm(" in module
    assert "apiRequest<{valid:boolean;row_count:number;errors:" in module
