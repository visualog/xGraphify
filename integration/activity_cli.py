"""Explicit local receipt relay and read-only operating graph snapshot.

This does not intercept Codex, change its MCP config, or monitor conversations.
An observed-app receipt is supplied by the operator from a real tool response;
its checksum is not a server signature. No general HTTP write endpoint exists.
"""
from pathlib import Path
import argparse
import json
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import activity
import backend
import native_builder as builder


def snapshot(source, destination):
    source, destination = Path(source).resolve(), Path(destination).absolute()
    if destination == source or source in destination.parents:
        raise ValueError('Snapshot must be outside the operating root')
    for p in (destination, *destination.parents):
        if p.is_symlink():
            raise ValueError('Refuse symlink destination')
    destination = destination.resolve()
    # Deliberately copy only graph display inputs and minimal source references.
    for relative in ('graphify-out/graph.json', 'graphify-out/graph.html',
                     'graphify-out/.graphify_analysis.json', 'graphify-out/.graphify_labels.json',
                     'graphify-out/GRAPH_REPORT.md', 'runtime/assets/vis-network.min.js', 'input/projects.json'):
        raw = activity.regular(source / relative)
        target = destination / relative
        if any(p.is_symlink() for p in (target, *target.parents)):
            raise ValueError('Refuse symlink snapshot output')
        target.parent.mkdir(parents=True, exist_ok=True)
        builder.atomic_bytes(target, raw)
    lessons = backend.all_lessons(source)
    sources = backend.sources(source)
    builder.write_json(destination / 'runtime/observed-sources.json', {
        'lessons': {lid:{'absolute_path':row['absolute_path'], 'sha256':row['sha256'], 'status':row['status']} for lid,row in lessons.items()},
        'documents': [{k:d[k] for k in ('project_id','relative_path','absolute_path','sha256')} for d in sources['documents']]})
    builder.write_json(destination / 'runtime/activity-config.json', {
        'dataset':'operating-graph-readonly-snapshot',
        'source_graph_sha256':activity.digest(activity.regular(source / 'graphify-out/graph.json')),
        'notice':'실제 앱 호출의 선택 영수증을 명시적으로 전달 · 자동 상시 MCP 연결 아님'})
    result = builder.export_html(destination)
    return {'snapshot_graph_sha256':result['graph_inputs_sha256'][str(destination / 'graphify-out/graph.json')],
            'nodes':result['nodes'], 'edges':result['edges'], 'source_mutated':False}


def relay(root, receipt):
    name, args = receipt['tool'], receipt.get('arguments', {})
    if name not in {'search_documents','open_source','record_learning'}:
        raise ValueError('Relay accepts only the three existing observed app tools')
    output = receipt.get('output', {})
    if not receipt.get('error') and name == 'open_source':
        manifest = json.loads(activity.regular(Path(root) / 'runtime/observed-sources.json'))
        row = next((d for d in manifest['documents'] if d['project_id']==output.get('project_id') and d['relative_path']==output.get('relative_path')), None)
        if not row or activity.digest(activity.regular(row['absolute_path'])) != output.get('sha256') or row['sha256'] != output.get('sha256'):
            raise ValueError('Observed source receipt no longer matches current allowlist/SHA')
    if not receipt.get('error') and name == 'record_learning':
        checked = activity.canonical(root, output['lesson_id'], output['sha256'])
        if checked['status'] != 'candidate' or output.get('status') != 'candidate':
            raise ValueError('A recorded candidate receipt is required')
    return activity.observe(root, name, args, output, receipt.get('error'),
                            channel='observed-app', call_id=receipt['call_id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('snapshot','relay','canonical','attest'))
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    if args.action == 'snapshot':
        output = snapshot(args.source, args.root)
    elif args.action == 'relay':
        output = relay(args.root, json.load(sys.stdin))
    else:
        values = json.load(sys.stdin)
        name = 'review_learning' if args.action == 'canonical' else 'acknowledge_reuse'
        try:
            result = (activity.canonical(args.root, values['lesson_id'], values['expected_sha256'])
                      if args.action == 'canonical' else activity.acknowledge(args.root, values, channel='observed-app'))
        except Exception:
            activity.observe(args.root, name, values, error=True, channel='observed-app')
            raise
        output = activity.observe(args.root, name, values, result, channel='observed-app')
    print(json.dumps(output, ensure_ascii=False))


if __name__ == '__main__':
    main()
