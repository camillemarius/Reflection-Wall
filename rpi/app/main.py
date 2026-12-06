# main.py
# Start: "python -m app.main --pc" am PC, "python -m app.main" an der Wand.
import argparse
import logging
import os
import threading
import time

from dotenv import load_dotenv

from app.applications.animations_app import AnimationsApp
from app.applications.archive_app import ArchiveApp
from app.applications.chat_app import ChatApp
from app.applications.clock_app import ClockApp
from app.applications.dance_app import DanceApp, default_beat
from app.applications.eyes_app import EyesApp
from app.applications.mental_math_app import MentalMathApp
from app.applications.pegel_app import PegelApp
from app.applications.quiz_app import QuizApp
from app.applications.radar_app import RadarApp
from app.applications.radar_setup_app import RadarSetupApp
from app.applications.reflection_app import ReflectionApp
from app.applications.runner_app import RunnerApp
from app.applications.settings_apps import RadarSetupPlaceholder, ThemaApp, default_server_factory
from app.applications.stickman_app import StickmanApp
from app.applications.tuner_app import TunerApp
from app.driver.bus_rule import BusGuard
from app.driver.chatbot import localAPI, quote_ai
from app.driver.display.terminal_display import TerminalDisplay
from app.driver.display.wall_display import WallDisplay
from app.link.pi_link import LinkBusy, PiLink
from app.link.radar_switch import RadarSwitch
from app.link.ready import announce_ready
from app.link.serial_port import open_esp_port
from app.link.time_sync import send_time
from app.night_quote import CANDIDATES, make_night_quote
from app.system.net import wait_for_host
from app.system.power import can_power_off, power_off
from app.ui.activity import Activity, idle_minutes_from_env
from app.ui.app_host import DEFAULT_CONFIG_DIR, StopSignal
from app.ui.buttons import ExpanderButtons, KeyboardButtons, QueueButtons, _SmbusReader
from app.ui.link_dispatch import LinkDispatcher
from app.ui.attract import AttractApp
from app.ui.shell import Group, Shell, flatten

log = logging.getLogger(__name__)

EXPIRY_POLL_S = 1.0
SHELL_STOP_WAIT_S = 40.0  # leave() der Radar-Umschaltung wartet bis zu 30 s auf MODE|NORMAL
SESSION_POLL_S = 0.1      # so oft schaut der Wand-Modus nach stop, solange er wartet
READY_REPEAT_S = 10.0     # so oft geht READY noch einmal raus, solange SESSION fehlt (L3)
SHUTDOWN_WAIT_S = 10.0    # nach SHUTDOWN: power_off laeuft schon im Dispatcher
DONE_WAIT_S = 120.0       # nach DONE: so lange darf das SHUTDOWN des ESP brauchen
# So lange wartet das OK auf SHUTDOWN auf die freigegebene Anzeige. Unter der Frist des ESP
# fuer SHUTDOWN (T_shutdown, 60 s); deckt ein ganzes Bild bei haengendem INT_GPIO_EXP
# (Regel B wartet vor jedem der 12 Module bis zu 1 s).
RELEASE_WAIT_S = 45.0
SERVE_POLL_S = 1.0        # Takt des Wartens auf das Prozessende (Ctrl+C bricht es ab)
CONFIG_DIR = DEFAULT_CONFIG_DIR  # Themen und .thema_zuletzt fuer das Zitat der Nacht
GROQ_HOST = "api.groq.com"       # dorthin fragt write_to_ai
NET_WAIT_S = 45                  # 4A: so lange wartet das Zitat der Nacht aufs Netz
# Lokal (Ollama): so lange wartet der ESP auf GET. Die Firmware vor #13 wartet 120 s, die neue
# 900 s; erst wenn sie geflasht ist, ZITAT_FRIST_S=900 in .env setzen.
GET_WAIT_S = 120.0
GET_RESERVE_S = 12.0   # Antwort und Leitung: so lange vorher bricht auch eine laufende Frage ab
ASK_SHARE = 0.85       # nach diesem Teil der Zeit beginnt keine Frage mehr


class RadarPcPlaceholder:
    """Am PC gibt es kein Radar; der Menuepunkt bleibt, damit die Reihenfolge stimmt."""

    name = "RADAR"

    def run(self, ctx) -> None:
        ctx.display.show_lines(["RADAR NUR AN DER WAND", "BT4 ZURUECK"])
        while True:
            ctx.wait_button()


START_APP_ENV = "START_APP"  # Menuepunkt, der beim Start sofort laeuft (leer: Menue)


def build_apps(config_dir, radar_app=None, radar_setup_app=None):
    """Hauptmenue (in Gruppen) und Einstellungen.

    Oben stehen nur fuenf Punkte, damit die Wand mit vier Zeilen uebersichtlich bleibt:
    NACHDENKEN, MUSIK, SPIELEN, UHR und EINSTELLUNGEN (das haengt die Shell an).
    """
    chat = ChatApp(free_ram=quote_ai.unload)
    apps = [
        Group("NACHDENKEN", [
            ReflectionApp(config_dir=config_dir, free_ram=chat.release),
            ArchiveApp(config_dir=config_dir),
            chat,
            QuizApp(),
            MentalMathApp(),
        ]),
        Group("MUSIK", [
            DanceApp(beat_factory=default_beat, free_mic=chat.release),
            PegelApp(free_mic=chat.release),
            TunerApp(free_mic=chat.release),
        ]),
        Group("SPIELEN", [
            RunnerApp(),
            EyesApp(free_mic=chat.release),
            AnimationsApp(),
            StickmanApp(),
            radar_app if radar_app is not None else RadarPcPlaceholder(),
        ]),
        ClockApp(),
    ]
    settings = [ThemaApp(server_factory=default_server_factory(config_dir)),
                radar_setup_app if radar_setup_app is not None else RadarSetupPlaceholder()]
    return apps, settings


def build_attract(apps):
    """Ruhebild fuer das unberuehrte Menue: abwechselnd Uhr und Augen."""
    by_name = {getattr(app, "name", ""): app for app in flatten(apps)}
    chosen = [by_name[n] for n in ("UHR", "AUGEN") if n in by_name]
    return AttractApp(chosen) if chosen else None


def _log_shutdown() -> None:
    log.info("Ausschalten angefordert (herunterfahren nur im Wand-Modus von main)")


def run_wall(display, buttons, activity, stop_event, link=None, radar_factory=None,
             radar_setup_factory=None, config_dir=DEFAULT_CONFIG_DIR, on_shutdown=_log_shutdown,
             dispatcher=None, display_released=None) -> str:
    """Startet die Bildschirmfolge und gibt deren Stoppgrund zurueck.

    Mit link und ohne dispatcher: Tasten und SHUTDOWN des ESP gehen durch einen eigenen
    LinkDispatcher; laeuft die Frist fuer das automatische Aus ab, wird erst die Anwendung
    beendet und dann DONE gesendet.
    Mit dispatcher (Wand-Modus): main() hat ihn gestartet und stoppt ihn auch, display_released
    ist sein Event. DONE sendet dann nur main(), genau einmal.
    """
    apps, settings = build_apps(config_dir, radar_factory() if radar_factory else None,
                                radar_setup_factory() if radar_setup_factory else None)
    shell = Shell(display, buttons, apps, settings, activity, stop_event,
                  display_released=display_released, start_app=os.environ.get(START_APP_ENV),
                  attract=build_attract(apps))
    own = None  # eigener Dispatcher, nur ohne den von main()
    if dispatcher is None and link is not None:
        own = LinkDispatcher(link, buttons, activity, stop_event, shell.display_released,
                             on_shutdown=on_shutdown)
        own.start()

    result = []

    def run_shell() -> None:
        try:
            result.append(shell.run())
        except Exception:
            log.exception("Bildschirmfolge abgestuerzt")
            result.append("error")

    worker = threading.Thread(target=run_shell, name="shell", daemon=True)
    worker.start()
    try:
        expired = False
        while worker.is_alive():
            worker.join(EXPIRY_POLL_S)
            if worker.is_alive() and activity.expired():
                expired = True
                stop_event.set("idle")  # erst die Anwendung beenden (Radar gibt die Leitung frei)
                worker.join()
        if expired and result and result[0] == "idle" and own is not None:
            if not own.send_done():
                log.warning("DONE wurde nicht bestaetigt")
    finally:
        if worker.is_alive():
            # Ctrl+C oder Prozessende: die Anwendung beenden und auf sie warten, damit sie
            # aufraeumt (das Radar schaltet die Leitung mit leave() zurueck).
            stop_event.set("shutdown")
            worker.join(SHELL_STOP_WAIT_S)
            if worker.is_alive():
                log.warning("Bildschirmfolge nach %.0f s nicht beendet", SHELL_STOP_WAIT_S)
        if own is not None:
            own.stop()
    return result[0] if result else "error"


def _await_session(dispatcher, stop, link, clock=time.monotonic):
    """Grund der Sitzung ("HAND" oder "NACHT"); None, wenn vorher stop kam (R9).

    Fehlt SESSION, geht alle READY_REPEAT_S ein neues READY raus. Hatte der ESP nach seinem OK
    auf READY einen Reset, bevor er gesichert hat, steht er noch in EINSCHALTEN. Das neue READY
    bringt ihn in BETRIEB, und er sendet SESSION (L3)."""
    last = clock()
    while not dispatcher.session_event.wait(SESSION_POLL_S):
        if stop.is_set():
            return None
        if clock() - last >= READY_REPEAT_S:
            last = clock()
            _repeat_ready(link)
    return dispatcher.session_reason


def _repeat_ready(link) -> None:
    """Ein READY, ohne auf die Antwort zu warten; die braucht hier niemand."""
    try:
        link.request("READY")
    except LinkBusy:
        return  # eine Anfrage ist noch offen: beim naechsten Mal
    log.info("Kein SESSION nach READY, READY noch einmal")


def _hand_session(start_menu, stop, released) -> str:
    """SESSION|HAND: erst jetzt gehoert die Anzeige dem Pi (R5)."""
    released.clear()  # vor dem Blick auf stop: ab hier wartet ein SHUTDOWN auf die Freigabe
    try:
        if stop.is_set():  # SHUTDOWN kam schon mit: die Anzeige nicht mehr anfassen
            return stop.reason or "shutdown"
        return start_menu()
    finally:
        released.set()


def _night_session(dispatcher, stop, start_menu, released) -> str:
    """SESSION|NACHT: die Anzeige bleibt beim ESP (N2); GET|QUOTE beantwortet der Dispatcher.
    Der Pi beendet die Nacht nicht selbst, auch nicht mit DONE: Das SHUTDOWN des ESP beendet
    sie. Kommt vorher SESSION|HAND (BT2, N3), geht es weiter wie bei _hand_session; ein offenes
    GET wird trotzdem beantwortet."""
    while not stop.is_set():
        if dispatcher.hand_requested.wait(SESSION_POLL_S):
            return _hand_session(start_menu, stop, released)
    return stop.reason or "shutdown"


def _night_quote(yesterday):
    """quote_maker des Dispatchers; laeuft in dessen Arbeits-Thread. ZITAT_KI waehlt die KI:
    lokal (Ollama, ohne Netz) oder Groq. Es gibt keinen Rueckfall von lokal auf Groq."""
    if quote_ai.is_local():
        return _night_quote_local(yesterday)
    return _night_quote_groq(yesterday)


def _local_limit_s() -> float:
    try:
        wait_s = float(os.getenv("ZITAT_FRIST_S") or GET_WAIT_S)
    except ValueError:
        wait_s = GET_WAIT_S
    return max(GET_WAIT_S, min(wait_s, 900.0)) - GET_RESERVE_S


def _night_quote_local(yesterday):
    start = time.monotonic()
    limit_s = _local_limit_s()
    if not localAPI.wait_until_ready(NET_WAIT_S):
        return ("ERROR", "KI")

    def ask(messages):
        left = limit_s - (time.monotonic() - start)
        return localAPI.write_to_ai(messages, timeout_s=left)

    return make_night_quote(yesterday, ask, CONFIG_DIR, count=CANDIDATES,
                            time_left=lambda: time.monotonic() - start < limit_s * ASK_SHARE)


def _night_quote_groq(yesterday):
    """Gleich nach dem Start des
    Pi ist das Netz oft noch nicht da: erst warten, bis Groq erreichbar ist, hoechstens
    NET_WAIT_S, sonst ERROR|KI ohne Frage (4A). write_to_ai erst hier importieren, wie in
    chat_app: ein Fehler beim Import wird so zu ERROR|KI."""
    if not wait_for_host(GROQ_HOST, 443, NET_WAIT_S):
        log.warning("%s nach %d s nicht erreichbar: ERROR|KI", GROQ_HOST, NET_WAIT_S)
        return ("ERROR", "KI")
    from app.driver.chatbot.groqAPI import write_to_ai

    return make_night_quote(yesterday, write_to_ai, CONFIG_DIR)


def _await_power_off(dispatcher, result) -> None:
    """Nach der Sitzung: bei "idle" und "error" bittet der Pi mit DONE ums Ausschalten (nur
    hier, genau einmal); dann wartet er, bis der Dispatcher das SHUTDOWN erledigt hat.
    Kommt nach einem bestaetigten DONE kein SHUTDOWN, faehrt der Pi selbst herunter: er
    wollte ohnehin aus (M-4)."""
    wait_s = SHUTDOWN_WAIT_S
    done = False
    if result in ("idle", "error"):
        done = dispatcher.send_done()
        if not done:
            log.warning("DONE wurde nicht bestaetigt")
        wait_s = DONE_WAIT_S
    if dispatcher.shutdown_done.wait(wait_s):
        return
    if done:
        log.warning("Nach DONE %.0f s kein SHUTDOWN; der Pi faehrt selbst herunter", wait_s)
        dispatcher.shut_down_once()
    else:
        log.warning("Nach %.0f s nicht heruntergefahren; der ESP schaltet trotzdem ab", wait_s)


def _wait_for_process_end(sleep=time.sleep) -> None:
    """Nach der Sitzung: Leitung und Dispatcher bleiben an, bis systemd den Prozess beim
    Herunterfahren beendet. Sendet der ESP nach einem Reset SHUTDOWN noch einmal (R8), bekommt
    es so sein OK. Kehrt nie zurueck; Ctrl+C bricht mit KeyboardInterrupt ab."""
    while True:
        sleep(SERVE_POLL_S)


def _stop_quietly(name, action) -> None:
    try:
        action()
    except Exception:
        log.exception("%s nicht sauber beendet", name)


def _serve_wall(stop, activity_minutes) -> None:
    """Wand-Modus: READY, auf SESSION warten, Sitzung bedienen, auf das Herunterfahren warten.
    Danach weiter bedienen, bis der Prozess endet (I-1)."""
    if not can_power_off():  # R6, M-4
        log.error("sudoers-Regel fuer 'systemctl poweroff' fehlt: der Pi kann sich nicht selbst "
                  "herunterfahren, jedes Ende einer Sitzung trennt ihn hart (rpi/README.md)")
    import smbus2  # erst hier: auf dem PC nicht installierbar

    bus = smbus2.SMBus(1)  # ein Bus fuer Anzeige und Radar-Tasten
    guard = BusGuard()  # Regel B; belegt auch GPIO22 und liefert die Anwesenheit (R13)
    port = link = dispatcher = None
    try:
        guard.start()
        port = open_esp_port()
        link = PiLink(port)
        link.start()
        buttons = QueueButtons()
        activity = Activity(idle_minutes=activity_minutes, person_present=guard.radar_high)
        released = threading.Event()
        released.set()  # noch laeuft keine Bildschirmfolge: SHUTDOWN bekommt sofort OK
        dispatcher = LinkDispatcher(link, buttons, activity, stop, released,
                                    on_shutdown=power_off, release_wait_s=RELEASE_WAIT_S,
                                    quote_maker=_night_quote)
        dispatcher.start()

        def radar_buttons():
            return ExpanderButtons(bus=_SmbusReader(bus), bus_guard=guard)

        def radar_factory():
            return RadarApp(switch_factory=lambda: RadarSwitch(link, port),
                            buttons_factory=radar_buttons)

        def radar_setup_factory():
            return RadarSetupApp(switch_factory=lambda: RadarSwitch(link, port),
                                 buttons_factory=radar_buttons)

        def start_menu() -> str:
            display = WallDisplay(bus=bus, bus_guard=guard)
            display.start()  # schreibt schon: darum erst nach SESSION|HAND
            activity.touch()  # das automatische Aus zaehlt ab dem Menue, nicht ab READY
            return run_wall(display, buttons, activity, stop, link=link,
                            radar_factory=radar_factory,
                            radar_setup_factory=radar_setup_factory, dispatcher=dispatcher,
                            display_released=released)

        # announce_ready gibt False, wenn stop vor dem OK auf READY kam: ein SHUTDOWN, das der
        # Dispatcher schon bearbeitet. Dann gibt es keine Sitzung, bedient wird trotzdem.
        if announce_ready(link, stop):  # L1
            reason = _await_session(dispatcher, stop, link)
            if reason in ("HAND", "NACHT"):
                # Die genaue Zeit fuer den ESP, im Hintergrund: er braucht sie fuer den Nachtlauf
                threading.Thread(target=send_time, args=(link, stop), name="zeit-an-esp",
                                 daemon=True).start()
            if reason == "HAND":
                result = _hand_session(start_menu, stop, released)
            elif reason == "NACHT":
                result = _night_session(dispatcher, stop, start_menu, released)
            else:  # SHUTDOWN vor SESSION (R9): die Anzeige bleibt beim ESP
                result = stop.reason or "shutdown"
            _await_power_off(dispatcher, result)
        _wait_for_process_end()
    except KeyboardInterrupt:
        stop.set("shutdown")
    finally:
        if dispatcher is not None:
            _stop_quietly("Dispatcher", dispatcher.stop)
        if link is not None:
            _stop_quietly("Leitung zum ESP", link.stop)
        if port is not None:
            _stop_quietly("Port", port.close)
        _stop_quietly("BusGuard", guard.stop)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.main")
    parser.add_argument("--pc", action="store_true",
                        help="PC-Modus: Textanzeige im Terminal, Tasten 1-6 mit Enter")
    args = parser.parse_args(argv)

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    stop = StopSignal()
    activity_minutes = idle_minutes_from_env()

    if args.pc:
        display = TerminalDisplay()
        display.start()
        buttons = KeyboardButtons()
        buttons.start()
        activity = Activity(idle_minutes=activity_minutes)
        try:
            run_wall(display, buttons, activity, stop)
        except KeyboardInterrupt:
            stop.set("shutdown")
        return

    _serve_wall(stop, activity_minutes)


if __name__ == "__main__":
    main()
