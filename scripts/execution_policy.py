"""Validate recorded explicit user settings; never infer permission from prose."""
import hashlib
import json


def validate_authorization(record, model, effort, service_tier='default'):
    if service_tier not in {'default', 'fast', 'priority'}:
        raise ValueError('Unsupported service tier')
    if not all(isinstance(value, str) and value.strip() for value in (model, effort)):
        raise ValueError('Explicit model and reasoning effort are required')
    if not isinstance(record, dict) or record.get('authorized_by') != 'user':
        raise ValueError('Explicit user settings authorization is required')
    if not isinstance(record.get('user_statement'), str) or not record['user_statement'].strip():
        raise ValueError('Record the exact explicit human settings instruction')
    for key, value in [('model', model), ('reasoning_effort', effort), ('service_tier', service_tier)]:
        if record.get(key) != value:
            raise ValueError('User authorization does not match requested ' + key)
    if 'parent_settings' in record:
        expected = {'model': model, 'reasoning_effort': effort}
        if record['parent_settings'] != expected or service_tier != 'default':
            raise ValueError('Inherited calls must match the parent and use Standard')
    if service_tier != 'default' and record.get('accepts_additional_usage') is not True:
        raise ValueError('Fast/priority requires explicit acceptance of additional usage')
    # Structured declarations document an actual human instruction. This is
    # not a keyword classifier, an identity check, or permission to invent one.
    return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def resolve(record, model=None, effort=None, tier='default'):
    """Resolve before capacity discovery, cache lookup or network access."""
    if not isinstance(record, dict):
        raise ValueError('A parent settings authorization record is required')
    if model is None:
        model = record.get('model')
    if effort is None:
        effort = record.get('reasoning_effort')
    validate_authorization(record, model, effort, tier)
    return model, effort


def bind_args(args, record):
    args.model, args.effort = resolve(record, args.model, args.effort, args.service_tier)


def capture_parent(model, effort, statement):
    """The host supplies live session values, never profile defaults."""
    record = dict(authorized_by='user', user_statement=statement, model=model,
                  reasoning_effort=effort, service_tier='default',
                  parent_settings=dict(model=model, reasoning_effort=effort))
    resolve(record)
    return record


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Record authorized active parent settings once per run')
    parser.add_argument('--parent-model', required=True)
    parser.add_argument('--parent-effort', required=True)
    parser.add_argument('--statement-file', type=Path, required=True,
                        help='Private file containing the exact user instruction authorizing inheritance')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = capture_parent(args.parent_model, args.parent_effort,
                            args.statement_file.read_text(encoding='utf-8-sig'))
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(record, output, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
