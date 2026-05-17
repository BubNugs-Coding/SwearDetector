from __future__ import annotations

import asyncio
import queue
import threading
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Optional

import flet as ft

from swear_detector.beep import play_beep
from swear_detector.blacklist import add_custom_term, read_custom_terms, remove_custom_term
from swear_detector.config import Settings, load_settings, reload_blocklist
from swear_detector.detector import SwearDetector
from swear_detector.stats import clear_stats, daily_counts, summary

# Warm workshop palette — not dark-mode SaaS
CREAM = "#efe6d8"
PAPER = "#f7f2ea"
INK = "#141210"
INK_SOFT = "#4a4541"
RULE = "#c9bfb0"
HAZARD = "#f5c518"
LIVE = "#1b6b45"
LIVE_GLOW = "#d8f3e3"
ALERT = "#b91c1c"
ALERT_BG = "#fde8e8"
PANEL = "#2a2826"
PANEL_TEXT = "#c8ffda"
STANDBY_TEXT = "#8a8580"


def _hazard_bar() -> ft.Control:
    stripes = []
    for i in range(14):
        stripes.append(
            ft.Container(
                bgcolor=HAZARD if i % 2 == 0 else INK,
                expand=True,
                height=7,
            )
        )
    return ft.Row(stripes, spacing=0)


def _frame(
    content: ft.Control,
    bgcolor: str = PAPER,
    border_color: str = INK,
    border_width: int = 2,
    padding: int = 14,
) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=bgcolor,
        border=ft.border.all(border_width, border_color),
        border_radius=3,
        padding=padding,
    )


def _label_tag(text: str, bgcolor: str, color: str) -> ft.Container:
    return ft.Container(
        content=ft.Text(
            text,
            size=10,
            weight=ft.FontWeight.BOLD,
            color=color,
            font_family="Courier New",
        ),
        bgcolor=bgcolor,
        border=ft.border.all(2, INK),
        border_radius=2,
        padding=ft.padding.symmetric(horizontal=8, vertical=4),
    )


def _action_button(
    label: str,
    *,
    primary: bool = False,
    disabled: bool = False,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        label,
        disabled=disabled,
        style=ft.ButtonStyle(
            color=CREAM if primary else INK,
            bgcolor=INK if primary else PAPER,
            overlay_color=HAZARD if primary else RULE,
            side=ft.BorderSide(2, INK),
            shape=ft.RoundedRectangleBorder(radius=3),
            padding=ft.padding.symmetric(horizontal=18, vertical=16),
            text_style=ft.TextStyle(
                size=13,
                weight=ft.FontWeight.BOLD,
                font_family="Courier New",
            ),
        ),
        expand=True,
    )


async def _main(page: ft.Page, settings: Settings) -> None:
    page.title = "SwearDetector"
    page.bgcolor = CREAM
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    page.window.width = 460
    page.window.height = 820
    page.window.min_width = 420
    page.window.min_height = 640

    events: queue.Queue = queue.Queue()
    stop_event: Optional[Event] = None
    worker: Optional[threading.Thread] = None
    listening = False
    flash_task: Optional[asyncio.Task] = None

    bl = settings.blocklist

    badge_text = ft.Text(
        "OFF AIR",
        size=10,
        weight=ft.FontWeight.BOLD,
        color=INK_SOFT,
        font_family="Courier New",
    )
    on_air_badge = ft.Container(
        content=badge_text,
        bgcolor=RULE,
        border=ft.border.all(2, INK),
        border_radius=2,
        padding=ft.padding.symmetric(horizontal=8, vertical=4),
    )

    mic_status = ft.Text(
        "MIC: STANDBY",
        size=26,
        weight=ft.FontWeight.BOLD,
        color=STANDBY_TEXT,
        font_family="Courier New",
    )
    mic_hint = ft.Text(
        "Hit ARM MIC when you're ready. First launch loads the speech model.",
        size=12,
        color=INK_SOFT,
    )
    mic_panel = _frame(
        ft.Column([mic_status, ft.Container(height=6), mic_hint], spacing=0),
        bgcolor=PANEL,
        border_width=3,
        padding=18,
    )

    stamp_text = ft.Text(
        "CLEAN",
        size=10,
        weight=ft.FontWeight.BOLD,
        color=LIVE,
        font_family="Courier New",
    )
    hit_stamp = ft.Container(
        content=stamp_text,
        bgcolor=LIVE_GLOW,
        border=ft.border.all(2, INK),
        border_radius=2,
        padding=ft.padding.symmetric(horizontal=8, vertical=4),
    )
    hit_word = ft.Text(
        "—",
        size=36,
        weight=ft.FontWeight.BOLD,
        color=INK_SOFT,
        font_family="Courier New",
    )
    hit_context = ft.Text(
        "No violations yet. Keep it clean.",
        size=13,
        color=INK_SOFT,
        italic=True,
    )
    violation_panel = _frame(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            "LAST FLAG",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color=INK,
                            font_family="Courier New",
                        ),
                        ft.Container(expand=True),
                        hit_stamp,
                    ]
                ),
                ft.Divider(color=INK, height=1),
                hit_word,
                hit_context,
            ],
            spacing=10,
        ),
        bgcolor=PAPER,
        padding=16,
    )

    stat_beeps = ft.Text("0", font_family="Courier New", size=14, color=INK, weight=ft.FontWeight.BOLD)
    stat_terms = ft.Text(str(bl.total), font_family="Courier New", size=14, color=INK, weight=ft.FontWeight.BOLD)
    stat_model = ft.Text(settings.model_size, font_family="Courier New", size=14, color=INK, weight=ft.FontWeight.BOLD)

    def stat_cell(label: str, value: ft.Text) -> ft.Control:
        return ft.Column(
            [
                ft.Text(label, size=10, color=INK_SOFT, font_family="Courier New"),
                value,
            ],
            spacing=2,
            horizontal_alignment=ft.CrossAxisAlignment.START,
        )

    stats_bar = _frame(
        ft.Row(
            [
                stat_cell("BEEPS TODAY", stat_beeps),
                ft.Text("|", color=RULE, size=18),
                stat_cell("WORDS LOCKED", stat_terms),
                ft.Text("|", color=RULE, size=18),
                stat_cell("ENGINE", stat_model),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        bgcolor=PAPER,
        padding=12,
    )

    filter_summary = ft.Text(
        "",
        size=10,
        color=INK_SOFT,
    )
    custom_summary = ft.Text(
        "",
        size=10,
        color=INK_SOFT,
        font_family="Courier New",
    )
    add_error = ft.Text("", size=11, color=ALERT)
    word_field = ft.TextField(
        hint_text="add a word or phrase…",
        hint_style=ft.TextStyle(color=INK_SOFT, size=12),
        border_color=INK,
        focused_border_color=INK,
        bgcolor=PAPER,
        color=INK,
        cursor_color=INK,
        expand=True,
        text_size=13,
        content_padding=ft.padding.symmetric(horizontal=10, vertical=12),
    )
    custom_list = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)

    def update_blocklist_stats() -> None:
        bl_now = settings.blocklist
        personal = read_custom_terms(settings.custom_blacklist_path)
        stat_terms.value = str(bl_now.total)
        custom_summary.value = (
            f"{len(personal)} on your list"
            if personal
            else "your list is empty — add words below"
        )
        filter_summary.value = (
            f"{bl_now.total} total armed "
            f"({len(bl_now.words)} words, {len(bl_now.phrases)} phrases)"
        )

    def refresh_custom_list() -> None:
        terms = read_custom_terms(settings.custom_blacklist_path)
        rows: list[ft.Control] = []
        for term in terms:
            rows.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(
                                term,
                                size=12,
                                color=INK,
                                font_family="Courier New",
                                expand=True,
                            ),
                            ft.TextButton(
                                "remove",
                                data=term,
                                style=ft.ButtonStyle(
                                    color=ALERT,
                                    padding=ft.padding.symmetric(horizontal=8, vertical=0),
                                ),
                                on_click=on_remove_click,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    bgcolor=PAPER,
                    border=ft.border.only(bottom=ft.BorderSide(1, RULE)),
                    padding=ft.padding.symmetric(vertical=6),
                )
            )
        if not rows:
            rows.append(
                ft.Text(
                    "No personal terms yet.",
                    size=12,
                    color=INK_SOFT,
                    italic=True,
                )
            )
        custom_list.controls = rows

    def on_add_word(_: ft.ControlEvent) -> None:
        ok, msg = add_custom_term(settings.custom_blacklist_path, word_field.value or "")
        if not ok:
            add_error.value = msg
            page.update()
            return

        add_error.value = ""
        word_field.value = ""
        reload_blocklist(settings)
        update_blocklist_stats()
        refresh_custom_list()
        append_log(f"Blacklisted «{msg}».")
        page.update()

    def on_remove_click(e: ft.ControlEvent) -> None:
        term = str(e.control.data or "")
        if not term:
            return
        if remove_custom_term(settings.custom_blacklist_path, term):
            add_error.value = ""
            reload_blocklist(settings)
            update_blocklist_stats()
            refresh_custom_list()
            append_log(f"Removed «{term}» from your blacklist.")
        else:
            add_error.value = f"Could not remove «{term}»."
        page.update()

    add_word_btn = ft.OutlinedButton(
        "ADD",
        on_click=on_add_word,
        style=ft.ButtonStyle(
            color=INK,
            bgcolor=PAPER,
            side=ft.BorderSide(2, INK),
            shape=ft.RoundedRectangleBorder(radius=3),
            padding=ft.padding.symmetric(horizontal=16, vertical=14),
            text_style=ft.TextStyle(
                size=12,
                weight=ft.FontWeight.BOLD,
                font_family="Courier New",
            ),
        ),
    )
    word_field.on_submit = on_add_word

    blacklist_panel = _frame(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            "YOUR BLACKLIST",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color=INK,
                            font_family="Courier New",
                        ),
                        ft.Container(expand=True),
                        custom_summary,
                    ]
                ),
                ft.Row([word_field, add_word_btn], spacing=8),
                add_error,
                ft.Container(
                    content=custom_list,
                    height=108,
                    padding=ft.padding.only(top=4),
                ),
            ],
            spacing=8,
        ),
        bgcolor=PAPER,
        padding=14,
    )

    update_blocklist_stats()
    refresh_custom_list()

    stats_headline = ft.Text("", size=13, color=INK, font_family="Courier New")
    stats_chart_host = ft.Container(height=118)

    def build_daily_chart() -> ft.Control:
        daily = daily_counts(settings.stats_path, settings.stats_chart_days)
        if not any(d.count for d in daily):
            return ft.Container(
                content=ft.Text(
                    "No flags logged yet — data appears when you trigger a beep.",
                    size=12,
                    color=INK_SOFT,
                    italic=True,
                ),
                alignment=ft.alignment.center,
                height=140,
            )

        max_count = max(d.count for d in daily) or 1
        bars: list[ft.Control] = []
        for item in daily:
            bar_height = max(6, int(100 * item.count / max_count)) if item.count else 6
            bar_color = ALERT if item.count else RULE
            bars.append(
                ft.Column(
                    [
                        ft.Text(
                            str(item.count),
                            size=10,
                            color=INK if item.count else INK_SOFT,
                            font_family="Courier New",
                        ),
                        ft.Container(
                            width=22,
                            height=bar_height,
                            bgcolor=bar_color,
                            border=ft.border.all(1, INK),
                            border_radius=2,
                        ),
                        ft.Text(
                            item.label,
                            size=9,
                            color=INK_SOFT,
                            font_family="Courier New",
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=4,
                )
            )

        return ft.Row(
            bars,
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.END,
            expand=True,
        )

    def refresh_stats_panel() -> None:
        info = summary(settings.stats_path, settings.stats_chart_days)
        stats_headline.value = (
            f"Today: {info['today']}   ·   Last 7 days: {info['week']}   ·   "
            f"All time: {info['total']}"
        )
        stats_chart_host.content = build_daily_chart()
        stat_beeps.value = str(info["today"])

    def on_clear_stats(_: ft.ControlEvent) -> None:
        clear_stats(settings.stats_path)
        refresh_stats_panel()
        append_log("Stats history cleared.")
        page.update()

    stats_panel = _frame(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            "SWEAR LOG",
                            size=11,
                            weight=ft.FontWeight.BOLD,
                            color=INK,
                            font_family="Courier New",
                        ),
                        ft.Container(expand=True),
                        ft.TextButton(
                            "clear history",
                            style=ft.ButtonStyle(color=INK_SOFT),
                            on_click=on_clear_stats,
                        ),
                    ]
                ),
                stats_headline,
                ft.Text(
                    f"Daily flags (last {settings.stats_chart_days} days)",
                    size=10,
                    color=INK_SOFT,
                ),
                stats_chart_host,
            ],
            spacing=10,
        ),
        bgcolor=PAPER,
        padding=14,
    )

    refresh_stats_panel()

    log_lines: list[str] = ["Ready — mic is disarmed."]
    log_column = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO)

    def refresh_log() -> None:
        rows: list[ft.Control] = []
        for line in log_lines[-60:]:
            if "  " in line:
                stamp, msg = line.split("  ", 1)
            else:
                stamp, msg = "", line
            rows.append(
                ft.Row(
                    [
                        ft.Text(
                            stamp,
                            size=11,
                            color=INK_SOFT,
                            font_family="Courier New",
                            width=52,
                        ),
                        ft.Text(msg, size=12, color=INK, expand=True),
                    ],
                    spacing=8,
                )
            )
        log_column.controls = rows

    refresh_log()

    def append_log(message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        log_lines.append(f"{stamp}  {message}")
        refresh_log()

    arm_btn = _action_button("ARM MIC", primary=True)
    disarm_btn = _action_button("DISARM", disabled=True)
    beep_btn = _action_button("BEEP TEST")

    scroll_body = ft.Column(
        [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                "SWEAR",
                                size=28,
                                weight=ft.FontWeight.BOLD,
                                color=INK,
                                font_family="Courier New",
                                height=0.9,
                            ),
                            ft.Text(
                                "DETECTOR",
                                size=28,
                                weight=ft.FontWeight.BOLD,
                                color=INK,
                                font_family="Courier New",
                                height=0.9,
                            ),
                            ft.Text(
                                "mouth monitor · runs on your machine",
                                size=11,
                                color=INK_SOFT,
                                italic=True,
                            ),
                        ],
                        spacing=0,
                    ),
                    ft.Container(expand=True),
                    on_air_badge,
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            ft.Container(height=10),
            mic_panel,
            ft.Container(height=8),
            violation_panel,
            ft.Container(height=8),
            stats_bar,
            filter_summary,
            ft.Container(height=8),
            blacklist_panel,
            ft.Container(height=8),
            stats_panel,
            ft.Container(height=8),
            ft.Text(
                "TRANSCRIPT TAPE",
                size=10,
                weight=ft.FontWeight.BOLD,
                color=INK,
                font_family="Courier New",
            ),
            ft.Container(
                content=log_column,
                bgcolor=PAPER,
                border=ft.border.all(2, INK),
                border_radius=3,
                padding=12,
                height=88,
            ),
            ft.Container(height=8),
        ],
        spacing=0,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    control_bar = ft.Container(
        content=ft.Column(
            [
                ft.Row([arm_btn, disarm_btn], spacing=10),
                beep_btn,
            ],
            spacing=8,
        ),
        padding=ft.padding.only(left=20, right=20, top=10, bottom=12),
        bgcolor=CREAM,
        border=ft.border.only(top=ft.BorderSide(2, INK)),
    )

    page.add(
        ft.Column(
            [
                _hazard_bar(),
                ft.Container(content=scroll_body, padding=20, expand=True),
                control_bar,
                _hazard_bar(),
            ],
            spacing=0,
            expand=True,
        )
    )

    def set_mic_panel(label: str, hint: str, text_color: str, panel_bg: str = PANEL) -> None:
        mic_status.value = label
        mic_status.color = text_color
        mic_hint.value = hint
        mic_panel.bgcolor = panel_bg

    def set_on_air(live: bool) -> None:
        if live:
            badge_text.value = "ON AIR"
            badge_text.color = LIVE
            on_air_badge.bgcolor = LIVE_GLOW
        else:
            badge_text.value = "OFF AIR"
            badge_text.color = INK_SOFT
            on_air_badge.bgcolor = RULE

    def detector_callback(kind: str, **payload: object) -> None:
        events.put((kind, payload))

    async def flash_violation() -> None:
        violation_panel.bgcolor = ALERT_BG
        violation_panel.border = ft.border.all(4, ALERT)
        mic_panel.border = ft.border.all(4, ALERT)
        page.update()
        await asyncio.sleep(0.35)
        violation_panel.bgcolor = PAPER
        violation_panel.border = ft.border.all(2, INK)
        mic_panel.border = ft.border.all(3, INK)
        page.update()

    def handle_event(kind: str, payload: dict) -> None:
        nonlocal listening, stop_event, worker, flash_task

        if kind == "status":
            set_mic_panel("MIC: LOADING…", str(payload.get("message", "")), HAZARD, "#3a3628")
            set_on_air(False)
            append_log(str(payload.get("message", "")))
        elif kind == "ready":
            blocklist = payload.get("blocklist", bl)
            append_log(f"Engine online — {blocklist.total} terms armed.")
        elif kind == "calibrated":
            threshold = float(payload.get("threshold", 0))
            noise = float(payload.get("noise_floor", 0))
            append_log(f"Mic calibrated — sensitivity {threshold:.4f} (room {noise:.4f})")
        elif kind == "listening":
            listening = True
            set_on_air(True)
            set_mic_panel(
                "MIC: LIVE",
                "Listening. Say something you shouldn't and you'll hear it.",
                PANEL_TEXT,
                "#1f3d2e",
            )
            append_log("Mic armed. Listening.")
        elif kind == "heard":
            append_log(f'Heard: "{payload.get("text", "")}"')
        elif kind == "hit":
            match = str(payload.get("match", ""))
            text = str(payload.get("text", ""))
            hit_word.value = match.upper()
            hit_word.color = ALERT
            hit_context.value = f'Said: "{text}"'
            hit_context.color = INK
            hit_context.italic = False
            stamp_text.value = "FLAGGED"
            stamp_text.color = ALERT
            hit_stamp.bgcolor = ALERT_BG
            append_log(f"FLAG — «{match}» — punishment beep")
            refresh_stats_panel()
            if flash_task and not flash_task.done():
                flash_task.cancel()
            flash_task = page.run_task(flash_violation)
        elif kind == "beep":
            refresh_stats_panel()
            play_beep(settings.beep_volume)
        elif kind == "stopped":
            listening = False
            set_on_air(False)
            set_mic_panel(
                "MIC: STANDBY",
                "Disarmed. Press ARM MIC when you want another session.",
                STANDBY_TEXT,
                PANEL,
            )
            arm_btn.disabled = False
            disarm_btn.disabled = True
            refresh_stats_panel()
        elif kind == "error":
            msg = str(payload.get("message", "Unknown error"))
            set_mic_panel("MIC: ERROR", msg, ALERT, "#3d2020")
            set_on_air(False)
            append_log(f"Error — {msg}")
            arm_btn.disabled = False
            disarm_btn.disabled = True

    async def poll_events() -> None:
        while True:
            dirty = False
            try:
                while True:
                    kind, payload = events.get_nowait()
                    handle_event(kind, payload)
                    dirty = True
            except queue.Empty:
                pass
            if dirty:
                page.update()
            await asyncio.sleep(0.1)

    def on_arm(_: ft.ControlEvent) -> None:
        nonlocal stop_event, worker
        if worker and worker.is_alive():
            return

        arm_btn.disabled = True
        disarm_btn.disabled = False
        set_mic_panel("MIC: STARTING…", "Waking up the speech model…", HAZARD, "#3a3628")
        set_on_air(False)
        page.update()

        stop_event = Event()

        # Touch sounddevice on the main thread before the worker opens the mic (macOS).
        try:
            import sounddevice as sd

            sd.check_input_settings(
                samplerate=settings.sample_rate,
                channels=1,
                dtype="float32",
            )
        except Exception as exc:
            append_log(f"Mic check failed: {exc}")
            add_error.value = f"Microphone problem: {exc}"
            arm_btn.disabled = False
            disarm_btn.disabled = True
            page.update()
            return

        reload_blocklist(settings)
        update_blocklist_stats()
        detector = SwearDetector(settings, on_event=detector_callback)

        def work() -> None:
            try:
                detector.run(stop_event=stop_event)
            except Exception as exc:
                events.put(("error", {"message": str(exc)}))

        worker = threading.Thread(target=work, daemon=True)
        worker.start()

    def on_disarm(_: ft.ControlEvent) -> None:
        nonlocal stop_event
        if stop_event:
            stop_event.set()
        append_log("Disarming mic…")
        disarm_btn.disabled = True
        page.update()

    def on_beep_test(_: ft.ControlEvent) -> None:
        append_log("Manual beep test.")
        page.update()
        play_beep(settings.beep_volume)

    arm_btn.on_click = on_arm
    disarm_btn.on_click = on_disarm
    beep_btn.on_click = on_beep_test

    async def on_window_event(e: ft.WindowEvent) -> None:
        if e.data == "close" and stop_event:
            stop_event.set()

    page.window.on_event = on_window_event
    page.run_task(poll_events)


def run_gui(config_path: Optional[Path] = None) -> None:
    settings = load_settings(config_path)

    async def main(page: ft.Page) -> None:
        await _main(page, settings)

    ft.app(main)
