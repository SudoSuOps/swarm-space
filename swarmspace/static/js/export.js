document.getElementById('export-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  const fd = new FormData(form);
  const grades = Array.from(form.querySelector('select[name=grades]').selectedOptions).map(o => o.value);
  const limitRaw = fd.get('limit');
  const payload = {
    mode: fd.get('mode'),
    min_signal: parseFloat(fd.get('min_signal')),
    max_truth_risk: parseFloat(fd.get('max_truth_risk')),
    grades,
  };
  if (limitRaw) payload.limit = parseInt(limitRaw, 10);
  const res = await fetch('/api/export/jsonl', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const out = await res.json();
  document.getElementById('export-result').textContent = JSON.stringify(out, null, 2);
});
