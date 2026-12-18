# Agent notes

Run checks from the repository root.

```bash
python3 -m pip install -r requirements-dev.txt
cd ui/web && npm ci && npm run typecheck && npm run build && cd ../..
bash scripts/check.sh
```

Use `.cursor/skills/verify-agent-research-workspace/SKILL.md` to drive the loopback prototype. Keep the prototype on `127.0.0.1`. Do not treat alignment results as authorization. Do not lint or typecheck vendored trees under `spikes/`.
