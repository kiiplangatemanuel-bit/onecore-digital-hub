"""Real Chromium acceptance tests for encrypted offline POS recovery and replay.

These tests serve the production POS HTML/service worker unchanged. API responses are
isolated route fixtures; no database, provider, or production endpoint is contacted.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright


WEB_ROOT = Path(__file__).parents[1] / "app" / "web"


class PosStaticHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        files = {"/pos": ("pos.html", "text/html; charset=utf-8"),
                 "/pos-sw.js": ("pos-sw.js", "application/javascript; charset=utf-8")}
        if path not in files:
            self.send_error(404)
            return
        filename, content_type = files[path]
        body = (WEB_ROOT / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def _api_payload(route, state):
    request = route.request
    path = urlsplit(request.url).path.removeprefix("/api/v1")
    if path == "/auth/login":
        return route.fulfill(json={"access_token": "browser-test-access-token"})
    if path == "/pos/catalog":
        return route.fulfill(json=[{
            "id": 11, "sku": "TEST-11", "name": "Test item",
            "sale_price": "25.00", "tax_rate": "0",
            "available_quantity": "100.000",
        }])
    if path == "/pos/loyalty/reward-policy":
        return route.fulfill(json={
            "configured": False, "currency": "KES",
            "earn_points_per_100_units": 1, "points_per_currency_unit": 100,
            "max_redemption_percent": "50.00", "is_active": False,
        })
    if path == "/pos/shifts/current":
        return route.fulfill(json=state.get("shift"))
    if path == "/pos/shifts/open":
        state["shift"] = {"id": 77, "branch_id": "branch-a"}
        return route.fulfill(json=state["shift"])
    if path == "/pos/shifts/77/reconciliation":
        return route.fulfill(json={
            "expected_cash": "0.00", "opening_cash": "0.00",
            "cash_sales": "0.00", "cash_refunds": "0.00", "cash_in": "0.00",
            "cash_out_and_safe_drops": "0.00", "counted_cash": None,
            "variance": None, "reconciliation_status": "open", "movements": [],
        })
    if path == "/pos/sync/monitor":
        return route.fulfill(json={
            "devices": 0, "active": 0, "stale": 0, "failed": 0,
            "pending_conflicts": 0, "items": [],
        })
    if path == "/pos/conflicts":
        return route.fulfill(json=[])
    if path == "/pos/operations/report":
        return route.fulfill(json={
            "sales_count": 0, "sales_total": "0.00",
            "shifts": {"open": 1, "closed": 0, "pending_review": 0},
            "unsettled_tenders": 0, "by_branch": [], "by_terminal": [],
        })
    if path == "/pos/sync":
        sale = json.loads(request.post_data or "{}")
        state["sync_requests"].append(sale["client_transaction_id"])
        behavior = state.get("sync_behavior")
        if behavior:
            return behavior(route, sale, state)
        return route.fulfill(json={"id": 900 + len(state["sync_requests"]), "payments": []})
    return route.fulfill(json={})


@pytest.fixture
def pos_browser(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), PosStaticHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state = {"shift": None, "sync_requests": [], "sync_behavior": None}
    playwright = sync_playwright().start()
    profile = tmp_path / "chromium-profile"

    def launch():
        context = playwright.chromium.launch_persistent_context(
            str(profile), headless=True, args=["--no-sandbox"]
        )
        context.route("**/api/v1/**", lambda route: _api_payload(route, state))
        return context

    context = launch()
    page = context.new_page()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page.goto(base_url + "/pos")
    page.evaluate("navigator.serviceWorker.ready")
    page.locator('#login input[name="email"]').fill("cashier@example.test")
    page.locator('#login input[name="password"]').fill("not-a-real-password")
    page.locator('#login input[name="org"]').fill("1")
    page.locator('#login input[name="branch"]').fill("branch-a")
    page.locator('#login button').click()
    page.get_by_text("Signed in. POS catalogue and shift loaded.").wait_for()
    page.locator("#openShift").click()
    page.get_by_text("Cashier shift opened.").wait_for()

    yield {
        "playwright": playwright, "context": context, "page": page,
        "launch": launch, "profile": profile, "base_url": base_url,
        "state": state,
    }

    try:
        context.close()
    finally:
        playwright.stop()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _queue_sale(page, quantity="1"):
    current_count = int(page.locator("#queueCount").inner_text().split()[0])
    expected = f"{current_count + 1} transactions waiting to sync."
    page.locator('#sale select[name="product_id"]').select_option("11")
    page.locator('#sale input[name="quantity"]').fill(quantity)
    page.locator("#addToCart").click()
    page.locator("#checkout").click()
    page.wait_for_function(
        "(expected) => document.querySelector('#queueCount').textContent === expected",
        arg=expected,
    )


def _queue_count(page):
    return page.locator("#queueCount").inner_text()


def test_offline_queue_and_encrypted_session_survive_full_browser_restart(pos_browser):
    context = pos_browser["context"]
    page = pos_browser["page"]
    context.set_offline(True)
    _queue_sale(page)

    encrypted_before_restart = page.evaluate("""async () => {
      const db = await new Promise((resolve, reject) => {
        const request = indexedDB.open('onecore-pos-v1', 1);
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      const tx = db.transaction(['keys', 'queue', 'cache'], 'readonly');
      const key = await new Promise((resolve, reject) => {
        const request = tx.objectStore('keys').get('aes');
        request.onsuccess = () => resolve(request.result.value);
        request.onerror = () => reject(request.error);
      });
      const items = await new Promise((resolve, reject) => {
        const request = tx.objectStore('queue').getAll();
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      const session = await new Promise((resolve, reject) => {
        const request = tx.objectStore('cache').get('session');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      return {
        keyExtractable: key.extractable,
        queueHasCiphertext: items.length === 1 && Array.isArray(items[0].cipher) && Array.isArray(items[0].iv),
        queueHasNoPlainSale: items.length === 1 && !('client_transaction_id' in items[0]) && !('lines' in items[0]),
        sessionHasCiphertext: !!session && Array.isArray(session.cipher),
      };
    }""")
    assert encrypted_before_restart == {
        "keyExtractable": False, "queueHasCiphertext": True,
        "queueHasNoPlainSale": True, "sessionHasCiphertext": True,
    }

    # Close the persistent browser context (and its browser process), then relaunch
    # the same profile to model a full browser restart rather than a page reload.
    context.close()
    restarted = pos_browser["launch"]()
    restarted.set_offline(True)
    recovered_page = restarted.new_page()
    recovered_page.goto(pos_browser["base_url"] + "/pos")
    recovered_page.get_by_text("1 transactions waiting to sync.").wait_for()
    assert "Recovered shift #77" in recovered_page.locator("#shift").inner_text()
    assert "Encrypted POS session and queued sales recovered" in recovered_page.locator("#status").inner_text()
    restarted.close()


def test_foreground_sync_sends_encrypted_queue_in_fifo_order(pos_browser):
    page, state, context = pos_browser["page"], pos_browser["state"], pos_browser["context"]
    context.set_offline(True)
    _queue_sale(page, "1")
    first = page.evaluate("""async () => {
      const db = await new Promise((resolve, reject) => {
        const r = indexedDB.open('onecore-pos-v1', 1);
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const tx = db.transaction(['keys', 'queue'], 'readonly');
      const key = await new Promise((resolve, reject) => {
        const r = tx.objectStore('keys').get('aes');
        r.onsuccess = () => resolve(r.result.value); r.onerror = () => reject(r.error);
      });
      const records = await new Promise((resolve, reject) => {
        const r = tx.objectStore('queue').getAll();
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const plain = await crypto.subtle.decrypt(
        {name:'AES-GCM', iv:new Uint8Array(records[0].iv)}, key, new Uint8Array(records[0].cipher));
      return JSON.parse(new TextDecoder().decode(plain)).client_transaction_id;
    }""")
    _queue_sale(page, "2")
    second = page.evaluate("""async () => {
      const db = await new Promise((resolve, reject) => {
        const r = indexedDB.open('onecore-pos-v1', 1);
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const tx = db.transaction(['keys', 'queue'], 'readonly');
      const key = await new Promise((resolve, reject) => {
        const r = tx.objectStore('keys').get('aes');
        r.onsuccess = () => resolve(r.result.value); r.onerror = () => reject(r.error);
      });
      const records = await new Promise((resolve, reject) => {
        const r = tx.objectStore('queue').getAll();
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const decoded = [];
      for (const record of records) {
        const plain = await crypto.subtle.decrypt(
          {name:'AES-GCM', iv:new Uint8Array(record.iv)}, key, new Uint8Array(record.cipher));
        decoded.push(JSON.parse(new TextDecoder().decode(plain)));
      }
      return decoded.sort((a,b)=>Date.parse(a.offline_created_at)-Date.parse(b.offline_created_at))
        .map(sale=>sale.client_transaction_id);
    }""")
    assert len(second) == 2 and second[0] == first
    second_id = second[1]
    context.set_offline(False)
    page.locator("#sync").click()
    page.wait_for_function("document.querySelector('#queueCount').textContent.startsWith('0 transactions')")
    assert state["sync_requests"] == [first, second_id]


def test_lost_response_replays_same_idempotency_key_without_duplicate_sale(pos_browser):
    page, state, context = pos_browser["page"], pos_browser["state"], pos_browser["context"]
    context.set_offline(True)
    _queue_sale(page)
    accepted = set()
    attempts = []

    def drop_first_response(route, sale, shared):
        transaction_id = sale["client_transaction_id"]
        attempts.append(transaction_id)
        accepted.add(transaction_id)  # Server committed before the response was lost.
        if len(attempts) == 1:
            return route.abort()
        return route.fulfill(json={"id": 901, "payments": []})

    state["sync_behavior"] = drop_first_response
    context.set_offline(False)
    page.locator("#sync").click()
    page.get_by_text("Sync paused for", exact=False).wait_for()
    assert _queue_count(page).startswith("1 transactions")
    page.locator("#sync").click()
    page.wait_for_function("document.querySelector('#queueCount').textContent.startsWith('0 transactions')")
    assert len(attempts) == 2
    assert attempts[0] == attempts[1]
    assert len(accepted) == 1


def test_conflict_stops_fifo_replay_and_preserves_conflicted_and_later_sales(pos_browser):
    page, state, context = pos_browser["page"], pos_browser["state"], pos_browser["context"]
    context.set_offline(True)
    _queue_sale(page, "1")
    _queue_sale(page, "2")
    first_two = page.evaluate("""async () => {
      const db = await new Promise((resolve, reject) => {
        const r = indexedDB.open('onecore-pos-v1', 1);
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const tx = db.transaction(['keys', 'queue'], 'readonly');
      const key = await new Promise((resolve, reject) => {
        const r = tx.objectStore('keys').get('aes');
        r.onsuccess = () => resolve(r.result.value); r.onerror = () => reject(r.error);
      });
      const records = await new Promise((resolve, reject) => {
        const r = tx.objectStore('queue').getAll();
        r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error);
      });
      const values = [];
      for (const record of records) {
        const plain = await crypto.subtle.decrypt(
          {name:'AES-GCM', iv:new Uint8Array(record.iv)}, key, new Uint8Array(record.cipher));
        values.push(JSON.parse(new TextDecoder().decode(plain)));
      }
      return values.sort((a,b)=>Date.parse(a.offline_created_at)-Date.parse(b.offline_created_at))
        .map(sale=>sale.client_transaction_id);
    }""")
    state["sync_behavior"] = lambda route, sale, shared: route.fulfill(
        status=409, json={"detail": "stock conflict; supervisor review required"}
    )
    context.set_offline(False)
    page.locator("#sync").click()
    page.get_by_text("Sync paused for", exact=False).wait_for()
    assert state["sync_requests"] == [first_two[0]]
    assert _queue_count(page).startswith("2 transactions")
