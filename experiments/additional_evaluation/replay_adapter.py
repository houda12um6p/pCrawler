"""Record click attempts and condition completion around unchanged validator functions."""
import sys
from pathlib import Path

from common import write_new
from crawl_adapter import ClickCounter


def main():
    import scripts.validate_trigger as validator
    counter = ClickCounter()
    original = validator.action_locator
    validator.action_locator = lambda *args, **kw: counter.wrap(original(*args, **kw))
    conditions = []
    for name in ['run_full_path', 'run_prefix_control', 'run_no_action_control']:
        function = getattr(validator, name)

        def wrapped(*args, _function=function, _name=name, **kw):
            attempts, completed = counter.attempts, counter.completed
            result = _function(*args, **kw)
            conditions.append({'condition': _name, 'complete': result['complete'],
                               'incomplete_reason': result['incomplete_reason'],
                               'click_attempts': counter.attempts - attempts,
                               'completed_clicks': counter.completed - completed})
            return result

        setattr(validator, name, wrapped)
    output = Path(sys.argv[sys.argv.index('--output') + 1])
    if output.exists() or output.with_name('replay_accounting.json').exists():
        raise SystemExit('Output exists')
    try:
        validator.main()
    finally:
        write_new(output.with_name('replay_accounting.json'), {
            'click_attempts': counter.attempts, 'completed_clicks': counter.completed,
            'conditions_attempted': len(conditions), 'conditions': conditions})


if __name__ == '__main__':
    main()
