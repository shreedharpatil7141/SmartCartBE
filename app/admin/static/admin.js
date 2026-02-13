async function _post(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    credentials: "include"
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    alert(data.detail || data.error || "Request failed");
    throw new Error("Request failed");
  }
  return data;
}

async function stockInc(id, n) {
  const out = await _post(`/admin/products/${id}/stock`, { mode: "inc", value: n });
  document.getElementById(`stock-${id}`).innerText = out.stock_qty;
}

async function stockDec(id, n) {
  const out = await _post(`/admin/products/${id}/stock`, { mode: "dec", value: n });
  document.getElementById(`stock-${id}`).innerText = out.stock_qty;
}

async function stockSetPrompt(id) {
  const v = prompt("Set stock quantity:");
  if (v === null) return;
  const n = parseInt(v, 10);
  if (Number.isNaN(n) || n < 0) return alert("Enter a valid number >= 0");
  const out = await _post(`/admin/products/${id}/stock`, { mode: "set", value: n });
  document.getElementById(`stock-${id}`).innerText = out.stock_qty;
}
