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


def check_refocus_hold(interval, *, source, destination):
    """One externally delimited physical hold including focus out + in.

    Supply lines captured between the driver's *single* press and the drain
    after its release, with no other keys. source=None denotes a shortcut.
    Do not infer either boundary from the host's own key sequence numbers.
    """
    seq = None
    lost = back = released = False
    repeats = 0

    def check(ok, reason):
        if not ok:
            raise AssertionError(f'physical hold: {reason}')

    for line in interval:
        marker = re.search(r'\[ux-(state|input)\]', line)
        if not marker:
            continue
        item = json.loads(line[marker.end():])
        if marker[1] == 'state':
            if seq is not None and not item['active']:
                lost = True
            if lost and item['active']:
                check(item['focus'] == destination, 'unexpected return focus')
                back = True
            continue
        edge = item.get('phase')
        check(not released, 'extra input after release')
        if edge == 'down':
            check(seq is None, 'second down without physical release')
            seq = item['seq']
            check(type(seq) is int and item['slot'] == source
                  and item['route'] == ('app' if source is not None else 'shell'),
                  'wrong initial owner')
            continue
        check(seq is not None and edge in ('repeat', 'up'), 'missing press or untracked input')
        check(item['seq'] in (None, seq) and item['route'] == 'drop' and item['slot'] is None,
              'continued hold was delivered or relabelled')
        if edge == 'up':
            check(back, 'premature release')
            released = True
        elif back:
            repeats += 1
    check(back and repeats and released, 'incomplete focus, repeat or release evidence')
    return repeats


def check_trace(lines, *, require_loops=0, require=(), require_inputs=()):
    """Check one AUTO_OS_UX_TRACE session (iterable of text lines).

    Checks host projection and non-wheel routing. Pixels, delivery and app
    data need independent verification. Legacy records retain slot checks but
    cannot establish key ownership. Evidence requirements span one whole run.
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
    held = {}
    last_seq = 0
    activation = None
    picker_origin = None
    n = 0

    def check(ok, why):
        if not ok:
            raise AssertionError(f'line {n}: {why}')

    def check_key(item):
        nonlocal last_seq
        # One host sequence per physical press. Neither key codes nor typed
        # characters are needed to check owner continuity.
        check(set(item) == {'ws', 'slot', 'phase', 'seq', 'route', 'paired'},
              'invalid key trace fields')
        seq, edge, route = item['seq'], item['phase'], item['route']
        dest, paired = item['slot'], item['paired']
        focus = state['focus']
        check(edge in ('down', 'repeat', 'up') and route in ('app', 'shell', 'drop'),
              'invalid key route')
        check(type(paired) is bool and (not paired or (route == 'app' and edge != 'up')),
              'invalid key pairing')
        if route == 'app':
            check(type(dest) is int and dest == focus, 'input routed to wrong slot')
        else:
            check(dest is None, 'consumed key leaked to a slot')

        if edge == 'down':
            check(type(seq) is int and seq > last_seq, 'invalid key sequence')
            last_seq = seq
            if route == 'shell':
                check(state['active'], 'inactive desktop handled a shortcut')
                if state.get('menu'):
                    counts['menu_input'] += 1
            elif route == 'drop':
                check(focus is None or not previous[focus]['ready'], 'lost focused key press')
            if state['active'] and state['panel']:
                check(route == 'shell', 'panel did not consume key press')
            # Require a genuine, non-shortcut press on an empty desk with
            # live business windows elsewhere. Startup and show-desktop fail.
            live = [w for w in previous.values() if w['available']]
            empty = (route == 'drop' and state['active'] and not state['panel']
                     and not state['desktop'] and any(w['ready'] for w in live)
                     and all(w['ws'] != state['ws'] for w in live))
            if empty:
                counts['empty_input'] += 1
            if state['active']:
                held[seq] = dict(slot=dest, ws=state['ws'], paired=paired,
                                 empty=empty, cancelled=False)
            return

        if seq is None:
            # Unfocus can discard all press records. An unpaired release
            # or repeat may be observed but must never be delivered.
            check(route == 'drop', 'orphan key delivered')
            return
        check(type(seq) is int and seq in held, 'unknown or duplicate key release/repeat')
        key = held[seq]
        valid = key['slot'] is not None and not key['cancelled']
        if route == 'app':
            check(valid and key['slot'] == dest and key['ws'] == state['ws'],
                  'key changed owner')
        else:
            check(route == 'drop', 'shortcut repeated or fired on key-up')
        if edge == 'repeat':
            check(route != 'app' or paired == key['paired'], 'repeat changed input channel')
            return

        del held[seq]
        # Text is delivered as CharTyped only. A wire KeyPressed at a
        # continuously focused client must have exactly one matching key-up.
        check((route == 'app') == (valid and key['paired']), 'incorrect key release')
        if route == 'app':
            counts['key_pair'] += 1
        elif key['paired'] and key['cancelled']:
            counts['cancelled_key'] += 1
            if state['ws'] != key['ws'] and focus is not None:
                counts['cross_release'] += 1
        elif key['empty'] and state['ws'] != key['ws'] and focus is not None:
            counts['empty_release'] += 1

    for n, line in enumerate(lines, 1):
        marker = re.search(r'\[ux-(state|input|activation)\]', line)
        if not marker:
            continue
        item = json.loads(line[marker.end():])
        ws = item['ws']
        check(activation is None or marker[1] == 'state', 'activation interrupted')
        if marker[1] == 'activation':
            target = item['slot']
            check(state and state['desktop'] and target in previous
                  and previous[target]['available'] and previous[target]['ws'] == ws,
                  'invalid activation target')
            activation = (ws, target)
            continue
        if marker[1] == 'input':
            check(state and ws == state['ws'], 'input workspace differs from projection')
            dest = item['slot']
            focus = state['focus']
            if set(item) == {'ws', 'slot'}:
                # Legacy inputs and IME events have no press identity.
                check(dest == focus or (dest is None and focus is not None
                                        and not previous[focus]['ready']),
                      'input routed to wrong slot')
            else:
                check_key(item)
            if dest is not None and previous[dest]['ready'] and item.get('phase', 'down') == 'down':
                inputs[previous[dest]['app']] += 1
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
        check(sum(bool(item.get(k)) for k in ('menu', 'picker', 'switcher')) <= 1,
              'overlapping modal input owners')
        check(not item['switcher'] or (item['panel'] and mru), 'invalid switcher')
        for overlay in ('menu', 'picker'):
            check(not item.get(overlay) or item['panel'], f'{overlay} lost input ownership')
        if item.get('picker'):
            check(item['desktop'], 'picker did not expose the desktop')
            if state and not state.get('picker'):
                picker_origin = (state['ws'], state['desktop'], state['mru'])
        elif picker_origin is not None:
            check((ws, item['desktop']) == picker_origin[:2], 'picker restored the wrong desktop')
            prior_order = picker_origin[2]
            if set(prior_order) == set(item['mru']):
                check(prior_order == item['mru'], 'picker changed window order')
            counts['picker_exposed' if item['desktop'] else 'picker_return'] += 1
            picker_origin = None
        if activation is not None:
            check((ws, focus) == activation and not item['desktop'],
                  'activation exposed intermediate focus')
            counts['activation'] += 1
            counts['cross_activation' if state['ws'] != ws else 'same_activation'] += 1
            activation = None
        # Cancellation is permanent even if we return to the old window
        # before release. Slot + generation continuity is checked above.
        for key in held.values():
            if not item['active'] or key['slot'] != focus or key['ws'] != ws:
                key['cancelled'] = True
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
        for flag in ('panel', 'switcher', 'desktop', 'menu', 'picker'):
            opened = item.get(flag) and not (state and state.get(flag))
            if flag != 'desktop' or not item.get('picker'):
                counts[flag] += bool(opened)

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
    check(activation is None, 'activation missing final projection')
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

    def exposed(self):
        desk = self.desk(focus=None, mru=())
        desk['desktop'] = True
        for w in desk['windows']:
            w['visible'] = False
        return desk

    def key(self, seq, phase, ws=1, slot=None, *, paired=False, route=None):
        return dict(ws=ws, slot=slot, phase=phase, seq=seq, paired=paired,
                    route=route or ('drop' if slot is None else 'app'))

    def replay(self, *records, **requirements):
        def line(record):
            if isinstance(record, tuple):
                kind, record = record
            else:
                kind = 'state' if 'windows' in record else 'input'
            return f'[ux-{kind}] ' + json.dumps(record)

        return check_trace(map(line, records), **requirements)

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
        self.replay(a, empty, dict(ws=2, slot=None), self.key(1, 'down', 2), new,
                    self.key(1, 'up', 2), require=['empty_input', 'reopen'])
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, empty, dict(ws=2, slot=1))
        with self.assertRaisesRegex(AssertionError, 'stale slot'):
            self.replay(a, empty, a)
        with self.assertRaisesRegex(AssertionError, 'stale generation'):
            self.replay(a, empty, self.desk(slot=3))
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, empty, new, dict(ws=2, slot=2))

    def test_key_pair_and_cross_workspace_release(self):
        a, b = self.desk(), self.desk(2, 2, (2,))
        down = self.key(1, 'down', slot=1, paired=True)
        up = self.key(1, 'up', slot=1)
        dropped = self.key(1, 'up')
        self.replay(a, down, dict(down, phase='repeat'), up, require=['key_pair'])
        self.replay(a, down, b, self.key(1, 'repeat', 2), self.key(1, 'up', 2),
                    require=['cancelled_key', 'cross_release'])
        for edge in ('up', 'repeat'):
            with self.assertRaisesRegex(AssertionError, 'key changed owner'):
                self.replay(a, down, b, self.key(1, edge, 2, 2))
        with self.assertRaisesRegex(AssertionError, 'key changed owner'):
            self.replay(a, down, b, a, up)
        with self.assertRaisesRegex(AssertionError, 'incorrect key release'):
            self.replay(a, down, dropped)
        with self.assertRaisesRegex(AssertionError, 'duplicate key release'):
            self.replay(a, down, up, up)
        with self.assertRaisesRegex(AssertionError, 'invalid key trace fields'):
            self.replay(a, dict(down, text=''))

    def test_empty_press_requires_hidden_windows_and_matching_drop(self):
        empty = self.desk(2, None, (), slot=None)
        a = self.desk(slot=None)
        down = self.key(1, 'down', 2)
        self.replay(empty, down, a, self.key(1, 'up'), require=['empty_input', 'empty_release'])
        with self.assertRaisesRegex(AssertionError, 'key changed owner'):
            self.replay(empty, down, a, self.key(1, 'up', slot=1))
        for state, event in [
            (dict(empty, windows=[], bar=[]), down),
            (dict(empty, desktop=True), down),
            (empty, dict(ws=2, slot=None)),  # old logs lack physical key pairing
            (empty, dict(down, route='shell')),
            (empty, self.key(None, 'up', 2)),
        ]:
            with self.assertRaisesRegex(AssertionError, 'missing empty_input'):
                self.replay(state, event, require=['empty_input'])

    def test_menu_shortcut_and_focus_cancellation(self):
        a = self.desk()
        menu = dict(self.desk(focus=None), panel=True, menu=True)
        shell = self.key(1, 'down', route='shell')
        self.replay(a, menu, shell, self.key(1, 'repeat'), a, self.key(1, 'up'),
                    require=['menu', 'menu_input'])
        with self.assertRaisesRegex(AssertionError, 'menu lost input ownership'):
            self.replay(a, dict(a, menu=True))
        with self.assertRaisesRegex(AssertionError, 'wrong slot'):
            self.replay(a, menu, self.key(1, 'down', slot=1))
        with self.assertRaisesRegex(AssertionError, 'key changed owner'):
            self.replay(a, menu, shell, a, self.key(1, 'up', slot=1))
        with self.assertRaisesRegex(AssertionError, 'shortcut repeated'):
            self.replay(a, shell, dict(shell, phase='repeat'))
        inactive = dict(self.desk(focus=None), active=False)
        text = self.key(1, 'down', slot=1)
        self.replay(a, text, inactive, a, self.key(None, 'up'))
        with self.assertRaisesRegex(AssertionError, 'orphan key'):
            self.replay(a, text, inactive, a, self.key(None, 'up', slot=1))
        with self.assertRaisesRegex(AssertionError, 'incorrect key release'):
            self.replay(a, text, self.key(1, 'up', slot=1))

    def test_physical_hold_crosses_focus_without_new_press(self):
        a = self.desk()
        b = self.desk(2, 2, (2,))
        inactive = dict(self.desk(2, None, (2,)), active=False)
        press = self.key(17, 'down', slot=1)
        repeat = self.key(17, 'repeat', ws=2)
        up = self.key(17, 'up', ws=2)
        first = [press, b, repeat, inactive, b]
        self.replay(a, *first, repeat, up)

        def interval(records, source=1, destination=2):
            lines = ('[ux-{}] '.format('state' if 'windows' in r else 'input') + json.dumps(r)
                     for r in records)
            return check_refocus_hold(lines, source=source, destination=destination)

        self.assertEqual(interval([*first, repeat, up]), 1)
        with self.assertRaisesRegex(AssertionError, 'incomplete'):
            interval([*first, up])
        with self.assertRaisesRegex(AssertionError, 'key changed owner'):
            self.replay(a, press, dict(self.desk(focus=None), active=False), a,
                        self.key(17, 'repeat', slot=1))
        # The host can mint a perfectly well-formed new sequence for the
        # *same* hold. Only the independent driver knows it never let go.
        with self.assertRaisesRegex(AssertionError, 'second down'):
            interval([*first, self.key(18, 'down', ws=2, slot=2), dict(up, seq=18)])
        shortcut = dict(press, route='shell', slot=None)
        shown = self.exposed()
        chord = [shortcut, shown, dict(shown, active=False), shown]
        self.assertEqual(interval([*chord, dict(repeat, ws=1), dict(up, ws=1)], None, None), 1)
        with self.assertRaisesRegex(AssertionError, 'second down'):
            interval([*chord, dict(shortcut, seq=18)], None, None)

    def test_picker_must_not_commit_a_covered_switcher(self):
        calc = self.desk(focus=2, mru=(2, 1), split=False)
        notes = self.desk(mru=(1, 2), split=False)
        preview = self.desk(focus=None, mru=(2, 1), split=False, panel=True)
        picker = self.desk(focus=None, mru=(), split=False, panel=True)
        picker.update(desktop=True, switcher=False, picker=True)
        for w in picker['windows']:
            w['visible'] = False
        self.replay(calc, preview, picker, calc)
        with self.assertRaisesRegex(AssertionError, 'overlapping'):
            self.replay(calc, preview, dict(picker, switcher=True))
        with self.assertRaisesRegex(AssertionError, 'changed window order'):
            self.replay(calc, preview, picker, notes)

    def test_picker_restores_entry_mode(self):
        a, exposed = self.desk(), self.exposed()
        picker = dict(exposed, panel=True, picker=True)
        self.replay(a, picker, a, exposed, picker, exposed,
                    require=['picker', 'picker_return', 'picker_exposed'])
        for start, wrong in [(a, exposed), (exposed, a)]:
            with self.assertRaisesRegex(AssertionError, 'picker restored'):
                self.replay(start, picker, wrong)

    def test_existing_window_activation_commits_only_final_focus(self):
        a, b = self.desk(), self.desk(2, 2, (2,))
        exposed = self.exposed()
        target = ('activation', dict(ws=2, slot=2))
        self.replay(a, exposed, target, b, require=['activation', 'cross_activation'])
        self.replay(exposed, ('activation', dict(ws=1, slot=1)), a, require=['same_activation'])
        with self.assertRaisesRegex(AssertionError, 'intermediate focus'):
            self.replay(a, exposed, target, a, b)
        with self.assertRaisesRegex(AssertionError, 'invalid activation target'):
            self.replay(exposed, ('activation', dict(ws=1, slot=2)), b)
        with self.assertRaisesRegex(AssertionError, 'missing final projection'):
            self.replay(a, exposed, target)


if __name__ == '__main__':
    unittest.main()
