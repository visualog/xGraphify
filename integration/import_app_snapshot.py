"""Import minimal metadata explicitly obtained with supported Codex app tools.

This command cannot call the app connector itself. It is NOT a background agent.
"""
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace
import backend
import native_builder
import activity


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    raw=activity.regular(args.input)
    if len(raw)>100_000:raise ValueError('Snapshot too large')
    cleaned=workspace.normalize_snapshot(json.loads(raw),backend.registry(args.source_root))
    if args.output.exists():
        old=json.loads(activity.regular(args.output))
        if old.get('source')!='codex-app-list_threads':raise ValueError('Refuse overwriting unrelated data')
    if any(p.is_symlink() for p in (args.output,*args.output.parents)):raise ValueError('Symlink output rejected')
    native_builder.atomic_bytes(args.output,(json.dumps(cleaned,ensure_ascii=False,indent=2)+'\n').encode())
    print(json.dumps({'sessions':len(cleaned['sessions']),'observed_at':cleaned['observed_at'],'collection':'explicit-supported-tool-snapshot-only'}))

if __name__=='__main__':main()
