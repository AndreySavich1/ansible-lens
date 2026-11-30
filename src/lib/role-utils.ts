export function role_short(name: string): string {
  const base =
    name
      .replace(/\.git$/, "")
      .split("/")
      .pop() ?? name;
  return base.startsWith("ansible-role-") ? base.slice("ansible-role-".length) : base;
}
