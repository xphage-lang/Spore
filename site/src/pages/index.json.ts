// Static machine-readable index summary, regenerated with the
// site. Adapted from central registries' summary APIs to the
// decentralised model: a plain file, no server, no accounts.
// The authoritative index remains packages/*.toml in git.
import { loadPackages, latest, signatureState } from '../lib/packages';
import { docsFor, reverseDependencies } from '../lib/docs';

export function GET() {
  const packages = loadPackages().map(p => ({
    name: p.name,
    description: p.description,
    repository: p.repository,
    publisher: p.publisher ?? null,
    license: p.license,
    keywords: p.keywords ?? [],
    trust_level: p.trust_level ?? null,
    latest_version: latest(p).version,
    latest_signature: signatureState(p, latest(p)),
    versions: p.versions.map(v => v.version),
    dependencies: docsFor(p.name)?.dependencies ?? [],
    reverse_dependencies: reverseDependencies(p.name),
  }));
  return new Response(JSON.stringify({ registry: 'spore', packages }, null, 2),
    { headers: { 'Content-Type': 'application/json' } });
}
