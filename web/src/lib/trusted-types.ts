// The app's one Trusted Types policy ("kof", named in the CSP). It accepts nothing: no code of
// ours writes strings into an HTML or script sink, so any attempt fails loudly.

let created = false;

/** Create the "kof" policy once, where the browser supports Trusted Types. */
export function installTrustedTypesPolicy(): void {
  const tt = (globalThis as { trustedTypes?: TrustedTypePolicyFactoryLike }).trustedTypes;
  if (created || !tt) return;
  created = true;
  tt.createPolicy("kof", {
    createHTML: refuse,
    createScript: refuse,
    createScriptURL: refuse,
  });
}

/** Refuse every conversion to a trusted value. */
function refuse(): never {
  throw new TypeError("Trusted Types policy 'kof' accepts no strings.");
}

/** The part of the browser's TrustedTypePolicyFactory this module uses. */
interface TrustedTypePolicyFactoryLike {
  createPolicy(
    name: string,
    rules: { createHTML: () => never; createScript: () => never; createScriptURL: () => never },
  ): unknown;
}
