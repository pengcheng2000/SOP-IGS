export type WorkspaceKind = "cabinet" | "boost" | "cabinet-plan" | "aio" | "battery-box";

export type AppRoute =
  | { kind: "list" }
  | { kind: WorkspaceKind; id: string; step?: string };

const WORKSPACE_KINDS = new Set<string>(["cabinet", "boost", "cabinet-plan", "aio", "battery-box"]);

export function parseHashRoute(hash: string): AppRoute {
  const cleaned = hash.replace(/^#\/?/, "").trim();
  if (!cleaned) return { kind: "list" };
  const [kind, rawId, rawStep] = cleaned.split("/");
  if (!kind || !rawId || !WORKSPACE_KINDS.has(kind)) return { kind: "list" };
  return {
    kind: kind as WorkspaceKind,
    id: decodeURIComponent(rawId),
    step: rawStep ? decodeURIComponent(rawStep) : undefined,
  };
}

export function formatHashRoute(route: AppRoute): string {
  if (route.kind === "list") return "#/";
  const base = `#/${route.kind}/${encodeURIComponent(route.id)}`;
  return route.step ? `${base}/${encodeURIComponent(route.step)}` : base;
}

export function navigateHash(route: AppRoute, replace = false): void {
  const target = formatHashRoute(route);
  if (window.location.hash === target) return;
  if (replace) {
    window.history.replaceState(null, "", target);
  } else {
    window.location.hash = target;
  }
}
