"""The published integration kit must match the on-page examples and be safe to try."""
import os
import subprocess
import zipfile

from scripts.build_alchemy_developer_kit import OUTPUT, build


def test_public_kit_matches_website_and_default_commands_are_offline(tmp_path):
    assert OUTPUT.read_bytes() == build(), "Run python scripts/build_alchemy_developer_kit.py"
    with zipfile.ZipFile(OUTPUT) as archive:
        assert sorted(archive.namelist()) == [
            "README.en.md", "README.md", "check.mjs", "v1-lab.mjs", "v2.mjs", "v3.mjs",
        ]
        archive.extractall(tmp_path)
    guard = tmp_path / "guard.mjs"
    guard.write_text("""
import assert from 'node:assert/strict';
let count = 0;
globalThis.fetch = async (url, opts) => {
  assert.equal(process.argv[2], '--live');
  assert.equal(url, 'https://alchemy.aiself.vip/api/access/capabilities');
  assert.equal(opts.method, 'GET');
  assert.equal(opts.redirect, 'error');
  assert.equal(opts.headers.Authorization, 'Bearer fixture-secret');
  count++;
  return new Response('{"surfaces":["v1","v2","v3","lab"]}');
};
process.on('exit', () => assert.equal(count, process.argv[2] === '--live' ? 1 : 0));
""", encoding="utf-8")
    for args, expected in [
        (["check.mjs"], "Offline OK"), (["check.mjs", "--live"], "v1, v2, v3, lab"),
        (["v3.mjs"], "No request sent"), (["v2.mjs"], ""), (["v1-lab.mjs"], ""),
    ]:
        run = subprocess.run(
            ["node", "--import", "./guard.mjs", *args], cwd=tmp_path,
            env={**os.environ, "ALCHEMY_API_KEY": "fixture-secret"},
            capture_output=True, check=True, encoding="utf-8", timeout=15,
        )
        assert expected in run.stdout and "fixture-secret" not in run.stdout + run.stderr
    assert not list(tmp_path.glob("*.json"))
