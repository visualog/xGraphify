/* Topic labels sit below their markers, on the Astryx canvas surface. */
(() => {
  'use strict';
  const graph = globalThis.GraphifyGraph;
  if (!graph || typeof nodesDS === 'undefined') return;
  const root = document.documentElement;
  const topicIds = [...graph.nodeMeta.values()].filter(node => node.kind === 'topic').map(node => node.id);

  function applyContrast() {
    const color = getComputedStyle(document.body).color;
    const updates = [];
    for (const id of topicIds) {
      const node = nodesDS.get(id);
      if (node && node.font?.color !== color) updates.push({id, font: {...node.font, color}});
    }
    if (updates.length) nodesDS.update(updates);
  }

  new MutationObserver(applyContrast).observe(root, {attributes: true, attributeFilter: ['data-theme']});
  document.addEventListener('graphify-view-changed', applyContrast);
  applyContrast();
})();
