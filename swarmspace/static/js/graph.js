const TYPE_COLOR = {
  speaker: "#FFC857",
  topic: "#79C0FF",
  claim: "#7CFFB2",
  narrative: "#FF8FA3",
  space: "#C39BFF",
  block: "#9AA0A6",
};

let cy;

async function loadGraph() {
  const types = Array.from(document.querySelectorAll('.filters input[type=checkbox]'))
    .filter(c => c.checked)
    .map(c => c.dataset.type);
  const minScore = parseFloat(document.getElementById('min-score').value);
  const maxTr = parseFloat(document.getElementById('max-tr').value);
  const params = new URLSearchParams();
  types.forEach(t => params.append('types', t));
  params.append('min_score', minScore);
  params.append('max_truth_risk', maxTr);
  const res = await fetch(`/api/graph?${params.toString()}`);
  const data = await res.json();

  const elements = [
    ...data.nodes.map(n => ({
      data: { id: n.id, label: n.label, type: n.type, score: n.score },
    })),
    ...data.edges.map(e => ({
      data: { source: e.source, target: e.target, relation: e.relation, weight: e.weight },
    })),
  ];

  if (!cy) {
    cy = cytoscape({
      container: document.getElementById('cy'),
      elements,
      style: [
        {
          selector: 'node',
          style: {
            'background-color': ele => TYPE_COLOR[ele.data('type')] || '#888',
            'label': 'data(label)',
            'color': '#e6edf3',
            'font-size': 9,
            'text-wrap': 'wrap',
            'text-max-width': 80,
            'text-valign': 'bottom',
            'text-margin-y': 4,
            'width': ele => 12 + 18 * ele.data('score'),
            'height': ele => 12 + 18 * ele.data('score'),
            'border-width': 1,
            'border-color': '#0b0d10',
          },
        },
        {
          selector: 'edge',
          style: {
            'curve-style': 'bezier',
            'width': 1,
            'line-color': '#2c3440',
            'target-arrow-color': '#2c3440',
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.6,
            'label': 'data(relation)',
            'font-size': 7,
            'color': '#5b6573',
            'text-rotation': 'autorotate',
          },
        },
      ],
      layout: { name: 'cose', animate: false, idealEdgeLength: 100, nodeRepulsion: 8000 },
    });
    cy.on('tap', 'node', evt => {
      const n = evt.target.data();
      const inspector = document.getElementById('inspector');
      inspector.innerHTML =
        `<h2>${n.type}</h2>
         <p><strong>${n.label}</strong></p>
         <p class="muted small">id: <code>${n.id}</code></p>
         <p class="muted small">score: ${n.score}</p>
         ${n.type === 'speaker' ? `<p><a href="/speakers/${n.id}">open speaker view →</a></p>` : ''}`;
    });
  } else {
    cy.elements().remove();
    cy.add(elements);
    cy.layout({ name: 'cose', animate: false, idealEdgeLength: 100, nodeRepulsion: 8000 }).run();
  }
}

document.getElementById('apply').addEventListener('click', loadGraph);
['min-score', 'max-tr'].forEach(id => {
  const el = document.getElementById(id);
  el.addEventListener('input', () => {
    document.getElementById(id + '-val').textContent = parseFloat(el.value).toFixed(2);
  });
});
loadGraph();
