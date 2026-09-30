# Maps photo carousel fixtures

These offline fixtures preserve recorded Android accessibility layouts used to
check the photo carousel, loading states, gallery, and scrolled gallery. The
immersive photo viewer is a negative example from the preceding failed replay.
Source identities and content hashes are recorded in [manifest.json](manifest.json).

For source publication, one contributor display name in `immersive.xml` and four
unrelated public review texts in `pending_2.xml` through `pending_5.xml` are replaced
with explicit synthetic placeholders. Only those five `text` attributes change.
The node hierarchy, bounds, resource IDs, control labels, task anchors, and state
metadata retain their recorded values. These copies are sanitized test inputs,
not byte-identical raw captures or a new device acceptance result.

Each affected manifest entry keeps `source_xml_sha256` for its original capture
and `xml_sha256` for the published fixture. Historical originals remain unchanged
in the maintainer's local-only archive; tests do not require that archive.
