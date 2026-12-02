/** Groups objects by their kind for the explorer tree, kinds in first-seen order, items keeping their own order. */
export function groupByKind(items) {
  const groups = new Map();
  for (const item of items) {
    if (!groups.has(item.kind)) groups.set(item.kind, []);
    groups.get(item.kind).push(item);
  }
  return [...groups].map(([kind, members]) => ({ kind, members }));
}
