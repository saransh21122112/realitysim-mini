const same = (a, b) => a.t === b.t && a.type === b.type && a.value === b.value;

/**
 * Branches only store their events, not a parent. A branch's parent is the latest earlier branch whose events are all
 * in it with exactly one fewer; the extra event is what the branch changed. Returns rows in depth-first order.
 */
export function branchTree(branches) {
  const info = branches.map((b, i) => {
    if (i === 0) return { index: 0, parent: null, added: null };
    for (let j = i - 1; j >= 0; j--) {
      const p = branches[j];
      if (p.events.length === b.events.length - 1 && p.events.every((e) => b.events.some((x) => same(e, x))))
        return { index: i, parent: j, added: b.events.find((x) => !p.events.some((e) => same(e, x))) };
    }
    return { index: i, parent: 0, added: b.events[b.events.length - 1] ?? null }; // not derivable: hang it off the base
  });
  const rows = [];
  const walk = (parent, depth) => info.filter((x) => x.parent === parent).forEach((x) => {
    rows.push({ ...x, name: branches[x.index].name, depth });
    walk(x.index, depth + 1);
  });
  rows.push({ ...info[0], name: branches[0]?.name, depth: 0 });
  walk(0, 1);
  return branches.length ? rows : [];
}
