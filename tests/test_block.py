# -*- coding: utf-8 -*-
"""Block-design fMRI run (paradigm from Eric Ichesco's mvast-fmri-task):
schedule and log contents, every way the run can end, manual start, the
serial trigger, and the helpers it adds to stimulus.py."""

import os
import sys
import threading
import time
import types
from datetime import datetime

import pygame
import pytest

import data
import runner
import stimulus
from config import BlockRunConfig, DEFAULT_BLOCK_INSTRUCTION_TEXT
from conftest import IMG1, IMG2, read_rows, key_event


@pytest.fixture
def ui(monkeypatch):
    state = {'messages': [], 'continue': True}
    def show_message(screen, text, wait_for_key=True, escape_quits=True, continue_keys=None):
        state['messages'].append((text.splitlines()[0], wait_for_key, continue_keys))
        return state['continue'] if wait_for_key else True
    monkeypatch.setattr(runner, "show_message", show_message)
    monkeypatch.setattr(runner.pygame.time, "wait", lambda ms: None)
    return state


@pytest.fixture
def scanner(monkeypatch):
    """Start signal arrives at once; `pulses` (seconds after it) are posted as '5' keystrokes."""
    state = {'pulses': [], 'start': 'scanner trigger', 'threads': [], 'manual_key': 'unset'}
    def wait(screen, key, manual_key=None):
        state['manual_key'] = manual_key
        if not state['start']: return None
        def send():
            t0 = time.perf_counter()
            for p in state['pulses']:
                time.sleep(max(0, p - (time.perf_counter() - t0)))
                if pygame.display.get_init(): pygame.event.post(key_event(pygame.K_5, "5"))
        th = threading.Thread(target=send, daemon=True); th.start(); state['threads'].append(th)
        return datetime.now(), time.perf_counter(), state['start']
    monkeypatch.setattr(runner, "wait_for_run_start", wait)
    yield state
    for th in state['threads']: th.join()


@pytest.fixture(autouse=True)
def pygame_always_shut_down():
    yield
    assert not pygame.get_init(), "runner left pygame initialised"


def block_config(tmp_path, cycles=2, fix=0.2, stim=0.3, instr=0.2):
    c = BlockRunConfig()
    c.participant_id, c.scanner = "B01", "GE"
    c.n_cycles, c.fixation_duration, c.stimulus_duration, c.instruction_duration = cycles, fix, stim, instr
    c.image1_path, c.image2_path, c.log_dir_participant = IMG1, IMG2, str(tmp_path / "runs")
    return c


def parse(path):
    rows = read_rows(path)
    header = {r[0]: r[1] for r in rows if len(r) == 2}
    i = rows.index(data.BLOCK_COLUMNS)
    blocks = []
    for r in rows[i + 1:]:
        if not r: break
        blocks.append(dict(zip(data.BLOCK_COLUMNS, r)))
    pulses = [r for r in rows if r and r[0] == 'Scanner_Pulse']
    return header, blocks, pulses


def test_defaults_match_the_source_paradigm():
    c = BlockRunConfig()
    assert (c.n_cycles, c.fixation_duration, c.stimulus_duration, c.hz) == (5, 20.0, 20.0, 8.0)
    assert c.instruction_duration == 10.0 and c.total_duration == 210.0
    assert c.instruction_text == DEFAULT_BLOCK_INSTRUCTION_TEXT and c.allow_manual_start is False
    assert c.display_index == 0 and c.display_mismatch_accepted is False


def test_completed_run_follows_the_schedule(tmp_path, ui, scanner):
    scanner['pulses'] = [0.25, 0.5, 0.75]
    r = runner.execute_block_run(block_config(tmp_path))
    assert r['status'] == 'completed' and r['cycles_completed'] == 2 and r['n_pulses'] == 3
    assert r['start_source'] == 'scanner trigger' and 0 <= r['onset_gap_s'] < 0.1
    assert ui['messages'][0][2] == (pygame.K_SPACE,)             # intro waits for SPACE only
    assert scanner['manual_key'] is None                          # manual start is off by default
    header, blocks, pulses = parse(r['files'][0])
    assert os.path.basename(r['files'][0]).startswith("block_PB01_")
    assert header['Run_Type'] == 'Block_fMRI' and header['Run_Status'] == 'completed'
    assert header['Cycles_Completed'] == '2' and header['Start_Source'] == 'scanner trigger'
    assert header['Planned_Total_Duration_s'] == '1.20' and header['Timestamp_End_Run']
    assert [(b['Block_Type'], b['Cycle']) for b in blocks] == [
        ('instruction', ''), ('fixation', '1'), ('checkerboard', '1'), ('fixation', '2'), ('checkerboard', '2')]
    assert [float(b['Planned_Onset_s']) for b in blocks] == [0.0, 0.2, 0.4, 0.7, 0.9]
    for b in blocks:                                              # each screen starts on its planned time
        assert 0 <= float(b['Onset_s']) - float(b['Planned_Onset_s']) < 0.06
    assert float(blocks[-1]['Offset_s']) == pytest.approx(1.2, abs=0.06)   # no drift over the run
    for b in blocks:
        assert (b['N_Flips'] != '') == (b['Block_Type'] == 'checkerboard')
    assert [round(float(p[2]), 2) for p in pulses] == pytest.approx([0.25, 0.5, 0.75], abs=0.03)
    assert header.get('N_Trigger_Pulses_During_Run') == '3'


def test_late_block_does_not_shift_later_blocks(tmp_path, ui, scanner, monkeypatch):
    real = runner.draw_fixation
    calls = []
    def slow_draw(screen):
        calls.append(1)
        if len(calls) == 1: time.sleep(0.1)                      # first fixation goes up 100 ms late
        return real(screen)
    monkeypatch.setattr(runner, "draw_fixation", slow_draw)
    r = runner.execute_block_run(block_config(tmp_path))
    _, blocks, _ = parse(r['files'][0])
    assert float(blocks[1]['Onset_s']) - float(blocks[1]['Planned_Onset_s']) > 0.09
    for b in blocks[2:]:
        assert float(b['Onset_s']) - float(b['Planned_Onset_s']) < 0.06


def test_no_instruction_and_no_fixation(tmp_path, ui, scanner):
    r = runner.execute_block_run(block_config(tmp_path, cycles=2, fix=0.0, stim=0.2, instr=0.0))
    _, blocks, _ = parse(r['files'][0])
    assert r['status'] == 'completed' and r['onset_gap_s'] is not None
    assert [b['Block_Type'] for b in blocks] == ['checkerboard', 'checkerboard']


def test_log_exists_while_running(tmp_path, ui, scanner, monkeypatch):
    seen = {}
    real = runner.run_flicker
    def check(*a, **k):
        path = next((tmp_path / "runs").glob("block_*.csv"))
        header, blocks, _ = parse(path)
        seen.setdefault('first', (header['Run_Status'], header['Start_Wall_Clock'] != '', [b['Block_Type'] for b in blocks]))
        return real(*a, **k)
    monkeypatch.setattr(runner, "run_flicker", check)
    runner.execute_block_run(block_config(tmp_path))
    assert seen['first'] == ('running', True, ['instruction'])


def test_abort_before_start(tmp_path, ui, scanner):
    scanner['start'] = None
    r = runner.execute_block_run(block_config(tmp_path))
    header, blocks, _ = parse(r['files'][0])
    assert r['status'] == 'aborted' and r['cycles_completed'] == 0 and r['onset_gap_s'] is None
    assert header['Run_Status'] == 'aborted' and header['Start_Wall_Clock'] == '' and blocks == []
    ui['continue'] = False
    assert runner.execute_block_run(block_config(tmp_path))['message'] == "Quit: intro"


@pytest.mark.parametrize("when,stage,cycles_done", [(0.1, 'instruction', 0), (0.3, 'fixation', 0),
                                                    (0.55, 'checkerboard', 0), (0.8, 'fixation', 1)])
def test_abort_at_each_stage_keeps_partial_log(tmp_path, ui, scanner, when, stage, cycles_done):
    def esc_later():
        time.sleep(when); pygame.event.post(key_event(pygame.K_ESCAPE))
    th = threading.Thread(target=esc_later, daemon=True); th.start()
    r = runner.execute_block_run(block_config(tmp_path))
    th.join()
    header, blocks, _ = parse(r['files'][0])
    assert r['status'] == 'aborted' and r['message'] == f"Quit: {stage}"
    assert r['cycles_completed'] == cycles_done and header['Cycles_Completed'] == str(cycles_done)
    assert blocks[-1]['Block_Type'] == stage
    assert float(blocks[-1]['Offset_s']) == pytest.approx(when, abs=0.08)


def test_write_failure_stops_the_run(tmp_path, ui, scanner, monkeypatch):
    started = []
    monkeypatch.setattr(runner, "run_flicker", lambda *a, **k: started.append(1))
    real = data.BlockDataHandler.save
    def save(self, *a, **k):
        if k.get('status') == 'running': raise OSError(28, "No space left on device")
        return real(self, *a, **k)
    monkeypatch.setattr(data.BlockDataHandler, "save", save)
    r = runner.execute_block_run(block_config(tmp_path))
    assert r['status'] == 'error' and "No space" in r['message'] and started == []


def test_errors_are_contained(tmp_path, ui, scanner, monkeypatch):
    c = block_config(tmp_path); c.display_index = 9
    r = runner.execute_block_run(c)
    assert r['status'] == 'error' and r['files'] == []
    c = block_config(tmp_path); c.image1_path = str(tmp_path / "nope.png")
    r = runner.execute_block_run(c)
    assert r['status'] == 'error' and parse(r['files'][0])[0]['Run_Status'] == 'error'
    monkeypatch.setattr(runner, "run_flicker", lambda *a, **k: 1 / 0)
    r = runner.execute_block_run(block_config(tmp_path))
    assert r['status'] == 'error' and "ZeroDivisionError" in r['message']


def test_manual_start_is_passed_through_and_logged(tmp_path, ui, scanner):
    scanner['start'] = 'manual'
    c = block_config(tmp_path); c.allow_manual_start = True
    r = runner.execute_block_run(c)
    assert scanner['manual_key'] == pygame.K_SPACE and r['start_source'] == 'manual'
    header, _, _ = parse(r['files'][0])
    assert header['Start_Source'] == 'manual' and header['Manual_Start_Allowed'] == 'yes'


def test_existing_block_files_are_found_for_the_participant_warning(tmp_path):
    for name in ("block_P7_20261201_101010.csv", "block_P70_20261201_101010.csv"):
        (tmp_path / name).write_text("x")
    assert [os.path.basename(p) for p in data.find_existing_runs(str(tmp_path), "7")] == ["block_P7_20261201_101010.csv"]


# --- stimulus helpers ----------------------------------------------------------------------

def test_wait_for_run_start(screen):
    pygame.event.post(key_event(pygame.K_SPACE, " "))             # ignored without manual_key
    pygame.event.post(key_event(pygame.K_5, "5"))
    assert stimulus.wait_for_run_start(screen, "5")[2] == 'scanner trigger'
    pygame.event.post(key_event(pygame.K_SPACE, " "))
    assert stimulus.wait_for_run_start(screen, "5", manual_key=pygame.K_SPACE)[2] == 'manual'
    pygame.event.post(key_event(pygame.K_ESCAPE))
    assert stimulus.wait_for_run_start(screen, "5", manual_key=pygame.K_SPACE) is None


def test_hold_until_logs_pulses_and_stops_on_escape(screen):
    got = []
    pygame.event.post(key_event(pygame.K_5, "5"))
    t0 = time.perf_counter()
    assert stimulus.hold_until(t0 + 0.05, trigger_key="5", on_trigger=got.append) is True
    assert time.perf_counter() - t0 == pytest.approx(0.05, abs=0.01) and len(got) == 1
    pygame.event.post(key_event(pygame.K_ESCAPE))
    assert stimulus.hold_until(time.perf_counter() + 5.0) is False


@pytest.mark.parametrize("text", [DEFAULT_BLOCK_INSTRUCTION_TEXT, "word " * 400, "", "one line"])
def test_instruction_screen_draws_in_the_scheme_colors(screen, text):
    stimulus.draw_instruction_screen(screen, text, (0, 0, 255), (255, 255, 0))
    assert screen.get_at((0, 0))[:3] == (0, 0, 255)
    if text.strip():
        colors = {screen.get_at((x, y))[:3] for x in range(0, 160, 2) for y in range(0, 120, 2)}
        assert len(colors) > 1                                    # some text was drawn


class FakeSerialModule(types.ModuleType):
    """Stands in for pyserial: Serial(port) yields the queued bytes one at a time."""
    class SerialException(Exception): pass
    def __init__(self, incoming=b"", fail_open=False):
        super().__init__("serial")
        mod = self
        self.closed = False
        class Serial:
            def __init__(self, port, baudrate=9600, timeout=None):
                if fail_open: raise mod.SerialException("port busy")
                self.data = list(incoming); mod.baud = baudrate
            def reset_input_buffer(self): pass
            def read(self, n):
                if self.data: return bytes([self.data.pop(0)])
                time.sleep(0.005); return b""
            def close(self): mod.closed = True
        self.Serial = Serial


def test_serial_trigger_posts_matching_bytes_as_keystrokes(screen, monkeypatch):
    fake = FakeSerialModule(b"x5T5")
    monkeypatch.setitem(sys.modules, "serial", fake)
    st = stimulus.SerialTrigger("COM3", "5"); st.start()
    time.sleep(0.15); st.close()
    events = [e for e in pygame.event.get() if e.type == pygame.KEYDOWN]
    assert len(events) == 2 and all(stimulus._event_matches_trigger(e, "5") for e in events)
    assert all(e.key not in (pygame.K_SPACE, pygame.K_ESCAPE) for e in events)
    assert fake.closed and fake.baud == 9600


def test_serial_trigger_starts_a_run(tmp_path, ui, monkeypatch):
    monkeypatch.setitem(sys.modules, "serial", FakeSerialModule(b"5"))
    c = block_config(tmp_path, cycles=1); c.serial_port = "COM3"
    r = runner.execute_block_run(c)
    assert r['status'] == 'completed' and r['start_source'] == 'scanner trigger'
    assert parse(r['files'][0])[0]['Trigger_Serial_Port'] == 'COM3'


def test_serial_problems_stop_before_the_display_opens(tmp_path, ui, monkeypatch):
    c = block_config(tmp_path); c.serial_port = "COM3"
    monkeypatch.setitem(sys.modules, "serial", FakeSerialModule(fail_open=True))
    r = runner.execute_block_run(c)
    assert r['status'] == 'error' and "COM3" in r['message'] and r['files'] == []
    monkeypatch.setitem(sys.modules, "serial", None)              # pyserial not installed
    r = runner.execute_block_run(c)
    assert r['status'] == 'error' and "pyserial" in r['message']
    assert stimulus.list_serial_ports() is None
