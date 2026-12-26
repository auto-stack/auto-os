"""PLAN-117. Exercise the actual assembly gate and replay desktop records."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class Assembly(unittest.TestCase):
    def test_nested_and_external_entries_cannot_be_masked_by_extra_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'os'
            root.mkdir()
            # A genuine, local submodule without an external fetch.
            def git(*args):
                subprocess.run(['git', '-C', root, *args], check=True, capture_output=True)

            git('init', '-q')
            nested = root / 'apps/term/app'
            nested.mkdir(parents=True)
            (nested / 'pac.at').touch()
            git('-C', 'apps/term', 'init', '-q')
            git('-C', 'apps/term', 'add', 'app/pac.at')
            git('-C', 'apps/term', '-c', 'user.email=test@example.org',
                '-c', 'user.name=Fixture', 'commit', '-qm', 'nested')
            git('config', '-f', '.gitmodules', 'submodule.term.path', 'apps/term')
            git('config', '-f', '.gitmodules', 'submodule.term.url', '../term')
            git('config', 'submodule.term.url', '../term')
            git('add', '.gitmodules', 'apps/term')
            for name in ('other', 'syslog'):
                path = root / 'apps' / name
                path.mkdir()
                (path / 'pac.at').touch()
            manifest = root / 'apps.manifest'
            manifest.write_text(json.dumps({'apps': [
                dict(id='term', repo='apps/term/app', status='active', kind='repo'),
                dict(id='ext', repo='../external', status='active', kind='repo'),
                dict(id='skip', repo='apps/missing', status='retired', kind='repo'),
            ]}))

            def scan():
                return subprocess.run(['bash', ROOT / 'scripts/check-app-submodules.sh'],
                                      env=dict(os.environ, APP_OS_ROOT=str(root)),
                                      capture_output=True, text=True, timeout=2)

            missing = scan()
            self.assertEqual(missing.returncode, 1, missing)
            self.assertIn('missing pac.at for [ext]', missing.stdout)
            external = root.parent / 'external'
            external.mkdir()
            (external / 'pac.at').touch()
            healthy = scan()
            self.assertEqual(healthy.returncode, 0, healthy)
            self.assertIn('manifest_repo_entries=2 missing_pac_at=0', healthy.stdout)
            manifest.write_text('{')
            invalid = scan()
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn('invalid apps.manifest', invalid.stderr)


def check_trace(lines, *, require_loops=0, require=(), require_inputs=()):
    """Check one AUTO_OS_UX_TRACE session (iterable of text lines).

    Checks host projection and non-wheel routing, not pixels, delivery or app
    data. Optional evidence requirements apply to a whole run, in any order.
    """
    counts = Counter(states=0, inputs=0, loops=0)
    inputs = Counter()
    state = None
    previous = {}
    identities = {}  # slot is never recycled, generation is per app
    generations = {}
    reopened = set()
    last_order = {}
    pair = None
    phase = 0
    n = 0

    def check(ok, why):
        if not ok:
            raise AssertionError(f'line {n}: {why}')

    for n, line in enumerate(lines, 1):
        marker = re.search(r'\[ux-(state|input)\]', line)
        if not marker:
            continue
        item = json.loads(line[marker.end():])
        ws = item['ws']
        if marker[1] == 'input':
            check(state and ws == state['ws'], 'input workspace differs from projection')
            dest = item['slot']
            focus = state['focus']
            # The first frame may not have arrived when a child acquires focus.
            check(dest == focus or (dest is None and focus is not None and not previous[focus]['ready']),
                  'input routed to wrong slot')
            if dest is not None and previous[dest]['ready']:
                inputs[previous[dest]['app']] += 1
            if not any(w['available'] and w['ws'] == ws for w in previous.values()):
                counts['empty_input'] += 1
            counts['inputs'] += 1
            continue

        count, focus = item['count'], item['focus']
        check(1 <= ws <= count and (not state or count >= state['count']), 'invalid workspace')
        windows = {w['slot']: w for w in item['windows']}
        check(len(windows) == len(item['windows']), 'duplicate slot')
        live = {}
        for slot, w in windows.items():
            app, gen, pid = w['app'], w['gen'], w['pid']
            check(slot > 0 and pid > 0 and gen > 0 and 1 <= w['ws'] <= count, 'invalid window')
            if slot in identities:
                check(slot in previous and identities[slot] == (app, gen, pid),
                      'stale slot or changed identity')
                old = previous[slot]
                check(old['available'] or not w['available'], 'retired slot reactivated')
                if w['available']:
                    if old['ws'] != w['ws']:
                        counts['move'] += 1
                        last_order[old['ws']] = [s for s in last_order.get(old['ws'], []) if s != slot]
                    counts['restore'] += old['min'] and not w['min']
            else:
                check(gen > generations.get(app, 0), 'stale generation on reopen')
                if app in generations:
                    reopened.add(slot)
                identities[slot] = app, gen, pid
                generations[app] = gen
            if w['available']:
                check(app not in live, 'two live instances of one app')
                live[app] = slot
                if w['ready'] and slot in reopened:
                    counts['reopen'] += 1
                    reopened.remove(slot)
            visible = w['available'] and w['ws'] == ws and not w['min'] and not item['desktop']
            check(w['visible'] == visible, 'stale workspace visibility')
            check(w['focused'] == (slot == focus), 'inconsistent window focus')

        bar = [str(slot) for slot in sorted(live.values())]
        check(item['bar'] == bar, 'stale or reordered taskbar')
        mru = [int(wid) for wid in item['mru']]
        visible = {slot for slot, w in windows.items() if w['visible']}
        check(len(mru) == len(visible) and set(mru) == visible, 'stale MRU membership')
        check(not item['switcher'] or (item['panel'] and mru), 'invalid switcher')
        owns_input = item['active'] and not item['panel'] and mru
        check(focus == (mru[0] if owns_input else None), 'focus differs from MRU or panel')
        # A raise promotes the selected window. It cannot reorder the others.
        # Keep the order per workspace even when that workspace is off screen.
        prior = last_order.get(ws, [])
        retained = visible.intersection(prior)
        if focus is not None:
            retained.discard(focus)
        check([s for s in prior if s in retained] == [s for s in mru if s in retained],
              'MRU order changed behind focus')
        if not item['desktop']:
            last_order[ws] = mru
        for flag in ('panel', 'switcher', 'desktop'):
            counts[flag] += item[flag] and not (state and state[flag])

        # Only count 1 -> 2 -> 1 while the same ready business windows are
        # split across these desks. A close/relaunch interrupts a partial loop.
        current = tuple(live.get(app) for app in ('015-notes', '011-calculator'))
        if current != pair:
            phase = 0
            pair = current
        if (None in pair or {windows[s]['ws'] for s in pair} != {1, 2}
                or not all(windows[s]['ready'] for s in pair)):
            phase = 0
        elif focus in pair and ws == (1, 2, 1)[phase]:
            phase += 1
            if phase == 3:
                counts['loops'] += 1
                phase = 1
        counts['states'] += 1
        previous, state = windows, item

    check(state, 'no ux-state records')
    check(counts['loops'] >= require_loops, 'missing two-workspace round trips')
    for key in require:
        check(counts[key] > 0, f'missing {key}')
    for app in require_inputs:
        check(inputs[app] > 0, f'missing input target {app}')
    return dict(counts, input_targets=dict(inputs))


class HostTrace(unittest.TestCase):
    """Sensitivity controls for the same reader used on host stderr."""

    def desk(self, ws=1, focus=1, mru=(1,), *, split=True, panel=False, slot=2, gen=1):
        windows = []
        for wid, app, home, generation in ((1, '015-notes', 1, 1),
                                           (slot, '011-calculator', 2 if split else 1, gen)):
            if wid is not None:
                windows.append(dict(slot=wid, gen=generation, pid=wid + 10, app=app, ws=home,
                                    visible=ws == home, min=False, focused=wid == focus,
                                    ready=True, available=True, rect=[20, 30, 500, 400]))
        return dict(ws=ws, count=2, desktop=False, active=True, panel=panel, switcher=panel,
                    focus=focus, windows=windows, mru=list(map(str, mru)),
                    bar=[str(w['slot']) for w in windows])

    def replay(self, *records, **requirements):
        return check_trace((('[ux-state] ' if 'windows' in r else '[ux-input] ') + json.dumps(r)
                            for r in records), **requirements)

    def test_same_count_switch_and_round_trip(self):
        a, b = self.desk(), self.desk(2, 2, (2,))
        key = dict(ws=2, slot=2)
        self.replay(a, b, key, a, b, a, require_loops=2, require_inputs=['011-calculator'])
        with self.assertRaisesRegex(AssertionError, 'round trips'):
            self.replay(a, b, a, a, require_loops=2)
        with self.assertRaisesRegex(AssertionError, 'stale workspace visibility'):
            self.replay(a, dict(a, ws=2))
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, b, dict(key, slot=1))
        with self.assertRaisesRegex(AssertionError, 'input workspace'):
            self.replay(a, key)

    def test_panel_mru_and_single_focus(self):
        a = self.desk(mru=(1, 2), split=False)
        panel = self.desk(1, None, (1, 2), split=False, panel=True)
        self.replay(a, panel, a, require=['switcher'])
        with self.assertRaisesRegex(AssertionError, 'MRU order'):
            self.replay(a, dict(panel, mru=['2', '1']))
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, panel, dict(ws=1, slot=1))
        a['windows'][1]['focused'] = True
        with self.assertRaisesRegex(AssertionError, 'window focus'):
            self.replay(a)

    def test_empty_desk_and_reopen(self):
        a, empty = self.desk(), self.desk(2, None, (), slot=None)
        new = self.desk(2, 3, (3,), slot=3, gen=2)
        self.replay(a, empty, dict(ws=2, slot=None), new, require=['empty_input', 'reopen'])
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, empty, dict(ws=2, slot=1))
        with self.assertRaisesRegex(AssertionError, 'stale slot'):
            self.replay(a, empty, a)
        with self.assertRaisesRegex(AssertionError, 'stale generation'):
            self.replay(a, empty, self.desk(slot=3))
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, empty, new, dict(ws=2, slot=2))


if __name__ == '__main__':
    unittest.main()
