import argparse
import json
import random
import sys
import time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.exploration_agent import load_configuration, request_decision
from network_safety import configured_origin, install_network_restriction, permitted_request

DEFAULT_URL = "http://127.0.0.1:8000/journey"
DEFAULT_OUTPUT = "data/raw/journey_crawl.json"
OBSERVATION_MILLISECONDS = 200
PAGE_RENDER_MILLISECONDS = 500
NAVIGATION_TIMEOUT_MILLISECONDS = 5000
DOM_READY_TIMEOUT_MILLISECONDS = 5000


def button_selector(button_id):
    return f"button[id={json.dumps(button_id)}]:visible"


def normalized_url(url):
    parsed_url = urlparse(url)
    return urlunparse((
        parsed_url.scheme.lower(),
        parsed_url.netloc.lower(),
        parsed_url.path or "/",
        "",
        parsed_url.query,
        ""
    ))


def normalize_link_prefix(prefix):
    parsed_url = urlparse(prefix)

    if (
        not prefix.startswith("/")
        or prefix.startswith("//")
        or parsed_url.scheme
        or parsed_url.netloc
        or parsed_url.params
        or parsed_url.query
        or parsed_url.fragment
        or "\\" in prefix
        or "%" in prefix
        or "//" in parsed_url.path
    ):
        raise ValueError("Link prefixes must be normalized absolute URL paths")

    normalized_path = urlparse(urljoin("http://127.0.0.1:8000/", parsed_url.path)).path.rstrip("/") or "/"

    if normalized_path == "/" or parsed_url.path.rstrip("/") != normalized_path:
        raise ValueError("Link prefixes must name a specific normalized URL path")

    return normalized_path


def allowed_link_path(destination, allowed_link_prefixes):
    path = urlparse(destination).path.rstrip("/") or "/"
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in allowed_link_prefixes)


def action_text(element):
    return " ".join((element.get_attribute("aria-label") or element.text_content() or "").split())


def safe_id_button(button):
    return not button.evaluate("element => Boolean(element.form) && element.type === 'submit'")


def unobstructed(element):
    return element.evaluate("""element => {
        const box = element.getBoundingClientRect()
        const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)
        return Boolean(top && (top === element || element.contains(top)))
    }""")


def safe_link_destination(page, link, allowed_link_prefixes, authorized_origin):
    href = link.get_attribute("href")
    name = action_text(link).lower()

    if (
        not href
        or link.get_attribute("download") is not None
        or link.get_attribute("target") not in {None, "", "_self"}
        or link.get_attribute("aria-disabled") == "true"
    ):
        return None

    destination = urljoin(page.url, href)
    parsed_url = urlparse(destination)

    if parsed_url.scheme not in {"http", "https"} or not permitted_request(destination, authorized_origin) or "%" in parsed_url.path or "\\" in parsed_url.path:
        return None
    if any(word in f"{parsed_url.path.lower()} {name}" for word in ["logout", "delete", "remove", "payment", "checkout", "purchase", "billing", "account"]):
        return None
    if link.get_attribute("data-pcrawler-safe-link") != "true" and not allowed_link_path(destination, allowed_link_prefixes):
        return None

    return normalized_url(destination)


def link_action(name, destination):
    return f"link:{json.dumps({'name': name, 'url': destination}, sort_keys=True, separators=(',', ':'))}"


def menu_link_action(menu, name, destination):
    return f"menu-link:{json.dumps({'menu': menu, 'name': name, 'url': destination}, sort_keys=True, separators=(',', ':'))}"


def menu_button_action(menu, name):
    return f"menu-button:{json.dumps({'menu': menu, 'name': name}, sort_keys=True, separators=(',', ':'))}"


def valid_tab_panel(page, tab):
    panel_id = tab.get_attribute("aria-controls")

    if not panel_id:
        return False

    return page.locator(f'[role="tabpanel"][id={json.dumps(panel_id)}]').count() == 1


def summary_locator(page, name):
    summaries = page.locator("summary")
    matches = []

    for index in range(summaries.count()):
        summary = summaries.nth(index)
        if action_text(summary) == name:
            matches.append(summary)

    return matches[0] if len(matches) == 1 else None


def safe_summary(summary):
    return summary.locator("a, button, input, select, textarea").count() == 0


def dialog_name(page, dialog):
    label = " ".join((dialog.get_attribute("aria-label") or "").split())
    labelled_by = (dialog.get_attribute("aria-labelledby") or "").split()

    if label:
        return label
    if labelled_by:
        labels = []
        for identifier in labelled_by:
            element = page.locator(f"[id={json.dumps(identifier)}]")
            if element.count() != 1:
                return ""
            text = action_text(element)
            if not text:
                return ""
            labels.append(text)
        return " ".join(labels)

    for selector in ["h1", "h2", "[role=heading]"]:
        headings = dialog.locator(selector)
        names = []
        dialog_box = dialog.bounding_box()
        for index in range(headings.count()):
            heading = headings.nth(index)
            name = action_text(heading)
            heading_box = heading.bounding_box()
            if (
                heading.is_visible()
                and name
                and heading_box
                and dialog_box
                and heading_box["y"] < dialog_box["y"] + dialog_box["height"] / 2
            ):
                names.append(name)
        if len(names) == 1:
            return names[0]

    return ""


def blocking_overlay_present(page):
    return page.evaluate("""() => {
        return [...document.body.querySelectorAll('*')].some(element => {
            const style = getComputedStyle(element)
            const box = element.getBoundingClientRect()
            return style.position === 'fixed'
                && style.pointerEvents !== 'none'
                && style.display !== 'none'
                && style.visibility !== 'hidden'
                && box.width >= window.innerWidth * .9
                && box.height >= window.innerHeight * .9
        })
    }""")


def foreground_overlay_dialog(page, dialog):
    if dialog.evaluate("element => element.tagName === 'DIALOG' && element.matches(':modal')"):
        return True
    if dialog.get_attribute("aria-modal") == "true":
        return True
    if not blocking_overlay_present(page):
        return False

    return dialog.evaluate("""element => {
        const box = element.getBoundingClientRect()
        const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)
        return Boolean(top && element.contains(top))
    }""")


def modal_candidates(page):
    dialogs = []
    candidates = page.locator("dialog[open], [role=dialog]")

    for index in range(candidates.count()):
        dialog = candidates.nth(index)
        if dialog.is_visible() and foreground_overlay_dialog(page, dialog):
            dialogs.append(dialog)

    return dialogs


def active_dialogs(page):
    dialogs = modal_candidates(page)
    names = [dialog_name(page, dialog) for dialog in dialogs]
    return [
        (dialog, name) for dialog, name in zip(dialogs, names)
        if name and names.count(name) == 1
    ]


def nonmodal_dialog_names(page):
    names = []
    dialogs = page.locator("[role=dialog]")

    for index in range(dialogs.count()):
        dialog = dialogs.nth(index)
        name = dialog_name(page, dialog)
        if dialog.is_visible() and name and not foreground_overlay_dialog(page, dialog):
            names.append(name)

    return sorted(name for name in names if names.count(name) == 1)


def active_menus(page):
    menus = []
    triggers = page.locator('[aria-haspopup="menu"][aria-expanded="true"]')

    for index in range(triggers.count()):
        trigger = triggers.nth(index)
        name = action_text(trigger)
        menu_id = trigger.get_attribute("aria-controls")

        if not trigger.is_visible() or not name or not menu_id:
            continue

        menu = page.locator(f'[role="menu"][id={json.dumps(menu_id)}]')
        if menu.count() != 1 or not menu.is_visible() or menu.locator('[role="menuitem"], [role="menuitemcheckbox"], [role="menuitemradio"]').count() == 0:
            continue

        menus.append((trigger, menu, name))

    names = [name for _, _, name in menus]
    return [(trigger, menu, name) for trigger, menu, name in menus if names.count(name) == 1]


def interaction_scope(page):
    dialogs = modal_candidates(page)

    if dialogs:
        named_dialogs = active_dialogs(page)
        if len(dialogs) == 1 and len(named_dialogs) == 1:
            return named_dialogs[0][0], True, None
        return None, True, None

    menus = active_menus(page)
    if len(menus) == 1:
        return menus[0][1], True, menus[0][2]

    return (None, True, None) if blocking_overlay_present(page) else (page, False, None)


def safe_modal_button(button, modal_active):
    if not modal_active:
        return True
    name = action_text(button).lower()
    return not any(word in name for word in ["delete", "remove", "purchase", "payment", "checkout", "billing", "account", "accept", "agree", "allow", "enable", "confirm", "submit", "sign in", "signin", "login", "log in", "authentication", "privacy", "permission", "language", "cookie", "preference"])


def safe_dismissal_button(button):
    name = action_text(button).lower()
    return (
        safe_id_button(button)
        and safe_modal_button(button, True)
        and (name == "close" or name == "dismiss" or name.startswith("close ") or name.startswith("dismiss "))
    )


def safe_menu_button(button):
    return (
        button.get_attribute("role") == "menuitem"
        and button.get_attribute("data-pcrawler-safe-menu-action") == "true"
        and safe_id_button(button)
        and safe_modal_button(button, True)
    )


def discover_buttons(page, allowed_link_prefixes, authorized_origin):
    scope, modal_active, menu_name = interaction_scope(page)
    if scope is None:
        return [], {}

    buttons = scope.locator("button")
    actions = []

    for index in range(buttons.count()):
        button = buttons.nth(index)
        button_id = button.get_attribute("id")

        if not button.is_visible() or not button.is_enabled() or not unobstructed(button) or not safe_id_button(button) or not safe_modal_button(button, modal_active):
            continue
        if menu_name:
            name = action_text(button)
            locator = scope.get_by_role("menuitem", name=name, exact=True)
            if name and safe_menu_button(button) and locator.count() == 1:
                actions.append((menu_button_action(menu_name, name), name))
            continue
        if button_id and button_id.strip():
            actions.append((button_id, action_text(button)))
            continue

        name = action_text(button)

        if (
            button.get_attribute("role") != "tab"
            and name
            and (button.get_attribute("type") == "button" or (modal_active and safe_dismissal_button(button)))
        ):
            locator = scope.get_by_role("button", name=name, exact=True)
            if locator.count() == 1:
                actions.append((f"button-name:{name}", name))

    links = scope.locator("a[href]")

    for index in range(links.count()):
        link = links.nth(index)

        if not link.is_visible() or not unobstructed(link):
            continue

        name = action_text(link)
        destination = safe_link_destination(page, link, allowed_link_prefixes, authorized_origin)

        if name and destination:
            locator = scope.get_by_role("link", name=name, exact=True)
            if menu_name:
                locator = scope.get_by_role("menuitem", name=name, exact=True)
                if locator.count() == 1:
                    actions.append((menu_link_action(menu_name, name, destination), name))
            elif locator.count() == 1:
                actions.append((link_action(name, destination), name))

    if menu_name:
        action_ids = [action_id for action_id, _ in actions]
        unique_ids = [action_id for action_id in action_ids if action_ids.count(action_id) == 1]
        action_texts = {action_id: text for action_id, text in actions if action_id in unique_ids}
        return unique_ids, action_texts

    tabs = scope.get_by_role("tab")

    for index in range(tabs.count()):
        tab = tabs.nth(index)
        name = action_text(tab)

        if (
            tab.is_visible()
            and unobstructed(tab)
            and tab.get_attribute("aria-disabled") != "true"
            and tab.get_attribute("aria-selected") != "true"
            and tab.evaluate("element => Boolean(element.closest('[role=tablist]'))")
            and valid_tab_panel(page, tab)
            and name
        ):
            locator = scope.get_by_role("tab", name=name, exact=True)
            if locator.count() == 1:
                actions.append((f"tab:{name}", name))

    details = scope.locator("details:not([open])")

    for index in range(details.count()):
        section = details.nth(index)
        summary = section.locator(":scope > summary")

        if summary.count() != 1 or not section.is_visible() or not summary.is_visible() or not unobstructed(summary) or not safe_summary(summary):
            continue

        name = action_text(summary)
        locator = summary_locator(scope, name) if name else None

        if locator:
            actions.append((f"details:{name}", name))

    action_ids = [action_id for action_id, _ in actions]
    unique_ids = [action_id for action_id in action_ids if action_ids.count(action_id) == 1]
    action_texts = {action_id: text for action_id, text in actions if action_id in unique_ids}
    return unique_ids, action_texts


def action_locator(page, action, allowed_link_prefixes, authorized_origin):
    scope, modal_active, menu_name = interaction_scope(page)
    if scope is None:
        raise RuntimeError("Active modal cannot be identified safely")

    if menu_name and action.startswith("menu-button:"):
        try:
            target = json.loads(action.removeprefix("menu-button:"))
        except json.JSONDecodeError as error:
            raise RuntimeError("Invalid menu action identifier") from error
        if not isinstance(target, dict) or target.get("menu") != menu_name or not isinstance(target.get("name"), str):
            raise RuntimeError("Invalid menu action identifier")
        button = scope.get_by_role("menuitem", name=target.get("name"), exact=True)
        if (
            button.count() == 1
            and button.is_visible()
            and button.is_enabled()
            and unobstructed(button)
            and safe_menu_button(button)
        ):
            return button

    if menu_name and action.startswith("menu-link:"):
        try:
            target = json.loads(action.removeprefix("menu-link:"))
        except json.JSONDecodeError as error:
            raise RuntimeError("Invalid menu action identifier") from error
        if not isinstance(target, dict) or target.get("menu") != menu_name or not isinstance(target.get("name"), str) or not isinstance(target.get("url"), str):
            raise RuntimeError("Invalid menu action identifier")
        link = scope.get_by_role("menuitem", name=target.get("name"), exact=True)
        if (
            link.count() == 1
            and link.is_visible()
            and unobstructed(link)
            and safe_link_destination(page, link, allowed_link_prefixes, authorized_origin) == target["url"]
        ):
            return link

    if menu_name:
        raise RuntimeError(f"Menu action cannot be replayed safely: {action}")

    id_button = scope.locator(button_selector(action))

    if id_button.count() == 1 and id_button.is_enabled() and unobstructed(id_button) and safe_id_button(id_button) and safe_modal_button(id_button, modal_active):
        return id_button

    if action.startswith("button-name:"):
        name = action.removeprefix("button-name:")
        button = scope.get_by_role("button", name=name, exact=True)

        if (
            button.count() == 1
            and button.is_visible()
            and button.is_enabled()
            and unobstructed(button)
            and button.get_attribute("id") is None
            and (button.get_attribute("type") == "button" or (modal_active and safe_dismissal_button(button)))
            and safe_modal_button(button, modal_active)
        ):
            return button

    if action.startswith("link:"):
        try:
            target = json.loads(action.removeprefix("link:"))
        except json.JSONDecodeError as error:
            raise RuntimeError("Invalid link action identifier") from error

        if not isinstance(target, dict) or not isinstance(target.get("name"), str) or not isinstance(target.get("url"), str):
            raise RuntimeError("Invalid link action identifier")

        link = scope.get_by_role("link", name=target["name"], exact=True)

        if link.count() == 1 and link.is_visible() and unobstructed(link) and safe_link_destination(page, link, allowed_link_prefixes, authorized_origin) == target["url"]:
            return link

    if action.startswith("tab:"):
        name = action.removeprefix("tab:")
        tab = scope.get_by_role("tab", name=name, exact=True)

        if (
            tab.count() == 1
            and tab.is_visible()
            and unobstructed(tab)
            and tab.get_attribute("aria-disabled") != "true"
            and tab.get_attribute("aria-selected") != "true"
            and tab.evaluate("element => Boolean(element.closest('[role=tablist]'))")
            and valid_tab_panel(page, tab)
        ):
            return tab

    if action.startswith("details:"):
        summary = summary_locator(scope, action.removeprefix("details:"))

        if (
            summary
            and summary.is_visible()
            and unobstructed(summary)
            and safe_summary(summary)
            and summary.evaluate("element => element.parentElement?.tagName === 'DETAILS' && !element.parentElement.open")
        ):
            return summary

    raise RuntimeError(f"Action cannot be replayed safely: {action}")


def state_markers(page):
    active_tabs = []
    tabs = page.get_by_role("tab")

    for index in range(tabs.count()):
        tab = tabs.nth(index)
        name = action_text(tab)

        if tab.is_visible() and tab.get_attribute("aria-selected") == "true" and valid_tab_panel(page, tab) and name:
            if page.get_by_role("tab", name=name, exact=True).count() == 1:
                active_tabs.append(f"tab:{name}")

    open_details = []
    details = page.locator("details[open]")

    for index in range(details.count()):
        section = details.nth(index)
        summary = section.locator(":scope > summary")

        if summary.count() == 1 and section.is_visible() and summary.is_visible() and safe_summary(summary):
            name = action_text(summary)
            if name and summary_locator(page, name):
                open_details.append(f"details:{name}")

    markers = {"active_tabs": sorted(active_tabs), "open_details": sorted(open_details)}
    dialogs = active_dialogs(page)
    menus = active_menus(page)
    if dialogs:
        markers["visible_dialogs"] = sorted(name for _, name in dialogs)
    if menus:
        markers["active_menus"] = sorted(name for _, _, name in menus)
    elif not dialogs and blocking_overlay_present(page):
        markers["blocking_overlay"] = "unknown"
    nonmodal_dialogs = nonmodal_dialog_names(page)
    if nonmodal_dialogs:
        markers["visible_nonmodal_dialogs"] = nonmodal_dialogs
    return markers


def overlay_diagnostic(page):
    dialogs = active_dialogs(page)
    menus = active_menus(page)
    blocking_overlay = blocking_overlay_present(page)
    return {
        "blocking_overlay": blocking_overlay,
        "supported_dialogs": sorted(name for _, name in dialogs),
        "active_menus": sorted(name for _, _, name in menus),
        "visible_nonmodal_dialogs": nonmodal_dialog_names(page),
        "obstructed": blocking_overlay and not dialogs and not menus
    }


def readiness_error(error):
    return "navigation_milestone_timeout" if "Timeout" in str(error) else "navigation_request_failure"


def document_ready(page, navigation_wait, render_milliseconds):
    started_at = time.perf_counter()
    page.locator("html").wait_for(state="attached", timeout=DOM_READY_TIMEOUT_MILLISECONDS)
    page.locator("body").wait_for(state="attached", timeout=DOM_READY_TIMEOUT_MILLISECONDS)
    page.wait_for_timeout(render_milliseconds)
    return {
        "navigation_wait": navigation_wait,
        "readiness_duration_seconds": time.perf_counter() - started_at,
        "document_ready": True,
        "snapshot_collected": False,
        "supported_actions_found": False,
        "failure_reason": None
    }


def explore_path(browser, monitor_script, url, path, headed, allowed_link_prefixes, authorized_origin, navigation_wait):
    context = None
    transitions_executed = 0
    blocked_requests = []
    readiness = {
        "navigation_wait": navigation_wait,
        "navigation_duration_seconds": None,
        "readiness_duration_seconds": None,
        "document_ready": False,
        "snapshot_collected": False,
        "supported_actions_found": False,
        "failure_reason": None
    }

    try:
        context = browser.new_context(service_workers="block")
        context.add_init_script(monitor_script)
        install_network_restriction(context, blocked_requests, authorized_origin)
        page = context.new_page()
        navigation_started_at = time.perf_counter()
        try:
            page.goto(url, wait_until=navigation_wait, timeout=NAVIGATION_TIMEOUT_MILLISECONDS)
        except Exception as error:
            readiness["navigation_duration_seconds"] = time.perf_counter() - navigation_started_at
            readiness["failure_reason"] = readiness_error(error)
            raise
        readiness["navigation_duration_seconds"] = time.perf_counter() - navigation_started_at
        try:
            readiness.update(document_ready(page, navigation_wait, PAGE_RENDER_MILLISECONDS))
            readiness["navigation_duration_seconds"] = readiness["navigation_duration_seconds"]
        except Exception as error:
            readiness["failure_reason"] = "document_readiness_failure"
            raise
        if not permitted_request(page.url, authorized_origin):
            raise ValueError(f"Navigation outside the configured origin: {page.url}")
        replay_events = page.evaluate("window.__pcrawlerEvents.slice()")
        document_id = page.evaluate("window.__pcrawlerDocumentId")

        if not document_id:
            raise RuntimeError("Instrumentation document identifier is unavailable")

        current_url = normalized_url(page.url)
        interaction_trace = [{
            "action_prefix": [],
            "phase": "initial_load",
            "events": replay_events,
            "document_changed": False,
            "document_id": document_id,
            "url": current_url
        }]
        attribution_complete = True
        navigation_observations = []

        for index, button_id in enumerate(path, start=1):
            event_boundary = len(replay_events)
            source_url = current_url
            source_document_id = document_id
            if headed:
                print(f"Executing action: {button_id}")
            try:
                action_locator(page, button_id, allowed_link_prefixes, authorized_origin).click()
            except Exception:
                readiness["failure_reason"] = "interaction_replay_failure"
                raise
            try:
                page.wait_for_load_state(navigation_wait, timeout=NAVIGATION_TIMEOUT_MILLISECONDS)
                action_readiness = document_ready(page, navigation_wait, 0)
                readiness["readiness_duration_seconds"] = action_readiness["readiness_duration_seconds"]
                readiness["document_ready"] = True
            except Exception as error:
                readiness["failure_reason"] = readiness_error(error) if "Timeout" in str(error) else "document_readiness_failure"
                raise
            transitions_executed += 1
            page.wait_for_timeout(OBSERVATION_MILLISECONDS)
            current_url = normalized_url(page.url)

            if not permitted_request(page.url, authorized_origin):
                raise ValueError(f"Navigation outside the configured origin: {page.url}")

            replay_events = page.evaluate("window.__pcrawlerEvents.slice()")
            document_id = page.evaluate("window.__pcrawlerDocumentId")

            if not document_id:
                raise RuntimeError("Instrumentation document identifier is unavailable")

            document_changed = document_id != source_document_id
            action_events = [] if document_changed else replay_events[event_boundary:]
            trace_entry = {
                "action_prefix": path[:index],
                "phase": "action",
                "events": action_events,
                "document_changed": document_changed,
                "source_url": source_url,
                "destination_url": current_url,
                "source_document_id": source_document_id,
                "destination_document_id": document_id
            }

            if document_changed:
                navigation_type = "different_url" if source_url != current_url else "same_url_reload"
                trace_entry["document_change_type"] = navigation_type
                trace_entry["navigation_load_events"] = replay_events
                attribution_complete = False
                navigation_observations.append({
                    "action_prefix": path[:index],
                    "source_url": source_url,
                    "destination_url": current_url,
                    "source_document_id": source_document_id,
                    "destination_document_id": document_id,
                    "document_change_type": navigation_type,
                    "events": replay_events,
                    "attribution_complete": False
                })

            interaction_trace.append(trace_entry)

        headings = page.locator("h1:visible")
        heading = headings.first.text_content() if headings.count() else ""
        buttons, button_texts = discover_buttons(page, allowed_link_prefixes, authorized_origin)
        readiness["snapshot_collected"] = True
        readiness["supported_actions_found"] = bool(buttons)
        state_identity = {"url": current_url, "heading": heading, "buttons": buttons}
        markers = state_markers(page)
        overlay = overlay_diagnostic(page)
        if markers["active_tabs"] or markers["open_details"] or markers.get("visible_dialogs") or markers.get("active_menus") or markers.get("visible_nonmodal_dialogs") or markers.get("blocking_overlay"):
            state_identity["dynamic_markers"] = markers
        state_id = json.dumps(state_identity, sort_keys=True)
        return {
            "id": state_id,
            "url": current_url,
            "heading": heading,
            "buttons": buttons,
            "button_texts": button_texts,
            "dynamic_markers": markers,
            "overlay": overlay,
            "path": path,
            "events": interaction_trace[-1]["events"],
            "interaction_trace": interaction_trace,
            "raw_replay_events": replay_events,
            "attribution_complete": attribution_complete,
            "document_id": document_id,
            "navigation_observations": navigation_observations,
            "blocked_requests": blocked_requests,
            "readiness": readiness
        }, None, transitions_executed, blocked_requests, readiness
    except Exception as error:
        return None, str(error), transitions_executed, blocked_requests, readiness
    finally:
        if context:
            context.unroute_all(behavior="ignoreErrors")
            context.close()


def novelty_components(entry, parent_feedback):
    feedback = parent_feedback.get(entry["from_state"], {})
    components = {
        "new_parent_button_ids": entry["parent_new_button_count"],
        "parent_button_count": entry["parent_button_count"],
        "parent_new_child_states": feedback.get("new_child_states", 0),
        "parent_known_child_states": feedback.get("known_child_states", 0),
        "path_depth": len(entry["path"])
    }
    score = (
        3 * components["new_parent_button_ids"]
        + components["parent_button_count"]
        + 2 * components["parent_new_child_states"]
        - 2 * components["parent_known_child_states"]
        - components["path_depth"]
    )
    return score, components


def fp_guided_components(entry, parent_feedback):
    novelty_score, novelty_score_components = novelty_components(entry, parent_feedback)
    feedback = parent_feedback.get(entry["from_state"], {})
    observed_api_methods = sorted(feedback.get("observed_api_methods", set()))
    positive_sibling_paths = sorted(feedback.get("event_positive_sibling_paths", set()))
    parent_api_method_count = len(observed_api_methods)
    positive_sibling_count = len(positive_sibling_paths)
    api_feedback_bonus = 5 * parent_api_method_count + 4 * positive_sibling_count
    priority_score = novelty_score + api_feedback_bonus
    components = {
        "generic_novelty_score": novelty_score,
        "novelty_score_components": novelty_score_components,
        "distinct_parent_api_method_count": parent_api_method_count,
        "previous_event_positive_sibling_count": positive_sibling_count,
        "api_feedback_bonus": api_feedback_bonus,
        "previously_available_evidence": {
            "parent_observed_api_methods": observed_api_methods,
            "event_positive_sibling_paths": [list(path) for path in positive_sibling_paths]
        }
    }
    return priority_score, components


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--max-states", type=int, default=10)
    parser.add_argument("--strategy", choices=["bfs", "random", "novelty", "fp_guided", "agent", "evidence_feedback"], default="bfs")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-expansions", type=int)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--slow-mo", type=int, default=0)
    parser.add_argument("--allow-link-prefix", action="append", default=[])
    parser.add_argument("--authorized-origin")
    parser.add_argument("--confirm-authorization", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--navigation-wait", choices=["domcontentloaded", "load", "networkidle"], default="domcontentloaded")
    parser.add_argument("--evidence-feedback")
    return parser.parse_args()


def validate_arguments(args):
    if args.max_depth < 0 or args.max_states < 1 or args.slow_mo < 0 or (args.max_expansions is not None and args.max_expansions < 1):
        raise SystemExit("Crawler limits must be positive")
    try:
        args.allow_link_prefix = [normalize_link_prefix(prefix) for prefix in args.allow_link_prefix]
    except ValueError as error:
        raise SystemExit(str(error)) from error
    try:
        args.authorized_origin = configured_origin(args.url, args.authorized_origin, args.confirm_authorization)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if args.strategy == "evidence_feedback" and not args.evidence_feedback:
        raise SystemExit("evidence_feedback strategy requires --evidence-feedback")


def read_evidence_feedback(path, max_depth):
    try:
        feedback = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"Unable to read evidence feedback: {error}") from error
    if not isinstance(feedback, dict) or feedback.get("feedback_schema_version") != "1.0":
        raise SystemExit("Evidence feedback must use schema 1.0")
    prior = set()
    for action_path in feedback.get("previously_explored_paths", []):
        if not isinstance(action_path, list) or len(action_path) > max_depth or not all(isinstance(action, str) and len(action) <= 240 for action in action_path):
            raise SystemExit("Evidence feedback contains an invalid prior path")
        prior.add(tuple(action_path))
    associations = []
    for item in feedback.get("validated_associations", []):
        if not isinstance(item, dict) or item.get("validation_status") != "completed" or item.get("assessment") != "reproducible_action_associated":
            continue
        action_path = item.get("interaction_path")
        if not isinstance(action_path, list) or not action_path or len(action_path) > max_depth or not all(isinstance(action, str) and len(action) <= 240 for action in action_path):
            continue
        if any(action.startswith(("link:", "menu-link:")) or "http://" in action or "https://" in action for action in action_path):
            continue
        finding_id = item.get("finding_id")
        if not isinstance(finding_id, str) or len(finding_id) > 100:
            continue
        associations.append({"finding_id": finding_id, "interaction_path": tuple(action_path)})
    if not isinstance(feedback.get("previously_explored_paths", []), list) or not isinstance(feedback.get("validated_associations", []), list):
        raise SystemExit("Evidence feedback paths and associations must be lists")
    return prior, associations


def main():
    args = parse_arguments()
    validate_arguments(args)
    if args.dry_run:
        print("pCrawler scope preflight")
        print(f"Authorized origin: {args.authorized_origin}")
        print("Permitted request methods: GET, HEAD")
        print(f"Permitted link prefixes: {args.allow_link_prefix}")
        print(f"Navigation readiness milestone: {args.navigation_wait}")
        print("Third-party resources and redirects outside the configured origin will be blocked.")
        print("Service workers are blocked. Browser routing is not an operating-system network sandbox.")
        return
    evidence_feedback_paths, validated_feedback = read_evidence_feedback(args.evidence_feedback, args.max_depth) if args.strategy == "evidence_feedback" else (set(), [])
    agent_configuration = load_configuration() if args.strategy == "agent" else None
    monitor_script = (ROOT / "instrumentation" / "monitor.js").read_text(encoding="utf-8")
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    initial_entry = {
        "path": [],
        "from_state": None,
        "action": None,
        "action_text": "",
        "parent_heading": "",
        "parent_new_button_count": 0,
        "parent_button_count": 0
    }
    frontier = deque([initial_entry]) if args.strategy == "bfs" else [initial_entry]
    random_generator = random.Random(args.seed)
    queued_paths = {()}
    discovered_ids = set()
    states = []
    transitions = []
    api_observations = []
    unique_api_observations = []
    raw_replay_observations = []
    navigation_observations = []
    readiness_diagnostics = []
    blocked_requests = []
    errors = []
    exploration_order = []
    novelty_decisions = []
    fp_guided_decisions = []
    agent_decisions = []
    agent_errors = []
    evidence_feedback_decisions = []
    seen_button_ids = set()
    parent_feedback = {}
    states_expanded = 0
    transitions_attempted = 0
    candidate_transitions_discovered = 0
    paths_queued = 1
    expansions_attempted = 0
    first_event_path = None
    first_event_expansion = None
    time_to_first_event_seconds = None
    stop_reason = "frontier_empty"
    started_at = time.perf_counter()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headed, slow_mo=args.slow_mo)
        try:
            while frontier:
                if args.max_expansions is not None and expansions_attempted >= args.max_expansions:
                    stop_reason = "max_expansions"
                    break
                if len(states) >= args.max_states:
                    stop_reason = "max_states"
                    break

                if args.strategy == "bfs":
                    entry = frontier.popleft()
                elif args.strategy == "random":
                    entry = frontier.pop(random_generator.randrange(len(frontier)))
                elif args.strategy == "novelty":
                    scored_entries = [novelty_components(candidate, parent_feedback) for candidate in frontier]
                    highest_score = max(score for score, _ in scored_entries)
                    tied_indexes = [
                        index for index, (score, _) in enumerate(scored_entries) if score == highest_score
                    ]
                    selected_index = tied_indexes[random_generator.randrange(len(tied_indexes))]
                    entry = frontier.pop(selected_index)
                    score, components = scored_entries[selected_index]
                    novelty_decisions.append({
                        "expansion": expansions_attempted + 1,
                        "path": entry["path"],
                        "priority_score": score,
                        "score_components": components
                    })
                elif args.strategy == "fp_guided":
                    frontier_entries = list(frontier)
                    scored_entries = [fp_guided_components(candidate, parent_feedback) for candidate in frontier_entries]
                    highest_score = max(score for score, _ in scored_entries)
                    tied_indexes = [
                        index for index, (score, _) in enumerate(scored_entries) if score == highest_score
                    ]
                    selected_index = tied_indexes[random_generator.randrange(len(tied_indexes))]
                    entry = frontier.pop(selected_index)
                    score, components = scored_entries[selected_index]
                    fp_guided_decisions.append({
                        "selection": expansions_attempted + 1,
                        "path": entry["path"],
                        "generic_novelty_score": components["generic_novelty_score"],
                        "distinct_parent_api_method_count": components["distinct_parent_api_method_count"],
                        "previous_event_positive_sibling_count": components["previous_event_positive_sibling_count"],
                        "api_feedback_bonus": components["api_feedback_bonus"],
                        "priority_score": score,
                        "previously_available_evidence": components["previously_available_evidence"],
                        "novelty_score_components": components["novelty_score_components"],
                        "frontier_priorities": [
                            {
                                "path": candidate["path"],
                                "generic_novelty_score": candidate_components["generic_novelty_score"],
                                "api_feedback_bonus": candidate_components["api_feedback_bonus"],
                                "priority_score": candidate_score
                            }
                            for candidate, (candidate_score, candidate_components) in zip(frontier_entries, scored_entries)
                        ]
                    })
                elif args.strategy == "evidence_feedback":
                    frontier_entries = list(frontier)
                    ranked = []
                    for index, candidate in enumerate(frontier_entries):
                        candidate_path = tuple(candidate["path"])
                        matched = [item for item in validated_feedback if len(candidate_path) == len(item["interaction_path"]) and candidate_path[:-1] == item["interaction_path"][:-1] and candidate_path[-1] != item["interaction_path"][-1] and candidate_path not in evidence_feedback_paths]
                        ranked.append((1 if matched else 0, index, matched))
                    best_score = max(item[0] for item in ranked)
                    chosen = next(item for item in ranked if item[0] == best_score)
                    selected_index = chosen[1]
                    entry = frontier.pop(selected_index)
                    evidence_feedback_decisions.append({
                        "selection": expansions_attempted + 1,
                        "path": entry["path"],
                        "priority_score": best_score,
                        "feedback_finding_ids": sorted({item["finding_id"] for item in chosen[2]}),
                        "previously_available_evidence": "completed reproducible action association" if chosen[2] else "no eligible prior validation signal",
                        "candidate_priorities": [{"path": candidate["path"], "priority_score": score} for score, index, _ in ranked for candidate in [frontier_entries[index]]]
                    })
                else:
                    if len(agent_decisions) >= 100:
                        error = "Agent call limit reached"
                        agent_errors.append(error)
                        errors.append({"path": None, "expansion": expansions_attempted, "error": error})
                        stop_reason = "agent_error"
                        break

                    remaining_budget = (
                        args.max_expansions - expansions_attempted
                        if args.max_expansions is not None
                        else args.max_states - len(states)
                    )
                    candidates = []

                    for candidate_index, candidate in enumerate(frontier):
                        feedback = parent_feedback.get(candidate["from_state"], {})
                        candidates.append({
                            "index": candidate_index,
                            "path": candidate["path"],
                            "last_action_text": candidate["action_text"],
                            "parent_heading": candidate["parent_heading"],
                            "depth": len(candidate["path"]),
                            "observed_api_methods": sorted(feedback.get("observed_api_methods", set())),
                            "parent_new_child_states": feedback.get("new_child_states", 0),
                            "parent_known_child_states": feedback.get("known_child_states", 0)
                        })

                    try:
                        decision = request_decision(agent_configuration, candidates, remaining_budget)
                    except RuntimeError as error:
                        agent_errors.append(str(error))
                        errors.append({
                            "path": None,
                            "expansion": expansions_attempted,
                            "error": str(error)
                        })
                        stop_reason = "agent_error"
                        break

                    entry = frontier.pop(decision["selected_candidate_index"])
                    decision["chosen_path"] = entry["path"]
                    agent_decisions.append(decision)
                    if args.headed:
                        print(f"Agent selected candidate {decision['selected_candidate_index']}: {entry['path']}")

                path = entry["path"]
                if args.headed:
                    print(f"Selected path: {path}")
                exploration_order.append(path)
                expansions_attempted += 1

                state, error, executed_transitions, path_blocked_requests, readiness = explore_path(browser, monitor_script, args.url, path, args.headed, args.allow_link_prefix, args.authorized_origin, args.navigation_wait)
                transitions_attempted += executed_transitions
                blocked_requests.extend({"interaction_path": path, **request} for request in path_blocked_requests)
                readiness_diagnostics.append({"path": path, **readiness})

                if error:
                    errors.append({
                        "path": path,
                        "expansion": expansions_attempted,
                        "transitions_executed": executed_transitions,
                        "error": error
                    })
                    continue

                if entry["from_state"] is not None:
                    transitions.append({
                        "from": entry["from_state"],
                        "action": entry["action"],
                        "to": state["id"]
                    })

                observation = {
                    "state_id": state["id"],
                    "path": path,
                    "events": state["events"],
                    "expansion": expansions_attempted,
                    "observed_at_seconds": time.perf_counter() - started_at
                }
                api_observations.append(observation)
                raw_replay_observations.append({
                    "state_id": state["id"],
                    "path": path,
                    "events": state["raw_replay_events"],
                    "attribution_complete": state["attribution_complete"],
                    "url": state["url"],
                    "document_id": state["document_id"]
                })
                navigation_observations.extend(state["navigation_observations"])

                if state["events"] and first_event_path is None:
                    first_event_path = path
                    first_event_expansion = expansions_attempted
                    time_to_first_event_seconds = time.perf_counter() - started_at

                if entry["from_state"] is not None:
                    feedback = parent_feedback[entry["from_state"]]

                    if state["id"] in discovered_ids:
                        feedback["known_child_states"] += 1
                    else:
                        feedback["new_child_states"] += 1

                    if state["events"]:
                        feedback["event_positive_sibling_paths"].add(tuple(path))

                if state["id"] in discovered_ids:
                    continue

                discovered_ids.add(state["id"])
                unique_api_observations.append(observation)
                states.append(state)
                states_expanded += 1
                candidate_transitions_discovered += len(state["buttons"])
                new_button_count = sum(button_id not in seen_button_ids for button_id in state["buttons"])
                seen_button_ids.update(state["buttons"])
                parent_feedback[state["id"]] = {
                    "new_child_states": 0,
                    "known_child_states": 0,
                    "observed_api_methods": {event["api"] for event in state["events"]},
                    "event_positive_sibling_paths": set()
                }

                if len(path) == args.max_depth:
                    continue

                for button_id in state["buttons"]:
                    next_path = path + [button_id]

                    if tuple(next_path) not in queued_paths and len(states) + len(frontier) < args.max_states:
                        frontier.append({
                            "path": next_path,
                            "from_state": state["id"],
                            "action": button_id,
                            "action_text": state["button_texts"].get(button_id, ""),
                            "parent_heading": state["heading"],
                            "parent_new_button_count": new_button_count,
                            "parent_button_count": len(state["buttons"])
                        })
                        queued_paths.add(tuple(next_path))
                        paths_queued += 1
        finally:
            browser.close()

    elapsed_seconds = time.perf_counter() - started_at
    api_events_observed = sum(len(observation["events"]) for observation in unique_api_observations)
    evidence = {
        "starting_url": args.url,
        "strategy": args.strategy,
        "seed": args.seed,
        "allowed_link_prefixes": args.allow_link_prefix,
        "navigation_wait": args.navigation_wait,
        "limits": {
            "max_depth": args.max_depth,
            "max_states": args.max_states,
            "max_expansions": args.max_expansions
        },
        "states": states,
        "transitions": transitions,
        "exploration_order": exploration_order,
        "novelty_decisions": novelty_decisions,
        "fp_guided_decisions": fp_guided_decisions,
        "evidence_feedback_decisions": evidence_feedback_decisions,
        "agent_decisions": agent_decisions,
        "agent_errors": agent_errors,
        "agent_summary": {
            "model": None if agent_configuration is None else agent_configuration["model"],
            "successful_calls": len(agent_decisions),
            "failed_calls": len(agent_errors)
        },
        "api_observations": api_observations,
        "unique_api_observations": unique_api_observations,
        "raw_replay_observations": raw_replay_observations,
        "navigation_observations": navigation_observations,
        "readiness_diagnostics": readiness_diagnostics,
        "blocked_requests": blocked_requests,
        "network_configuration": {
            "permitted_origin": args.authorized_origin,
            "allowed_methods": ["GET", "HEAD"],
            "service_workers": "block"
        },
        "errors": errors,
        "summary": {
            "states_discovered": len(states),
            "expansions_attempted": expansions_attempted,
            "states_expanded": states_expanded,
            "candidate_transitions_discovered": candidate_transitions_discovered,
            "paths_queued": paths_queued,
            "transitions_attempted": transitions_attempted,
            "action_transitions_attempted": transitions_attempted,
            "transitions_recorded": len(transitions),
            "api_events_recorded": api_events_observed,
            "api_events_observed": api_events_observed,
            "api_events": api_events_observed,
            "event_discovered": first_event_path is not None,
            "first_event_path": first_event_path,
            "first_event_expansion": first_event_expansion,
            "time_to_first_event_seconds": time_to_first_event_seconds,
            "elapsed_seconds": elapsed_seconds,
            "stop_reason": stop_reason,
            "errors_recorded": len(errors)
        }
    }
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    if args.strategy == "bfs":
        print("pCrawler - BFS Exploration")
    elif args.strategy == "random":
        print("pCrawler - Random Frontier Exploration")
    elif args.strategy == "novelty":
        print("pCrawler - Novelty-Guided Exploration")
    elif args.strategy == "fp_guided":
        print("pCrawler - Fingerprinting-Signal-Guided Exploration")
    elif args.strategy == "evidence_feedback":
        print("pCrawler - Prior-Evidence Feedback Exploration")
    else:
        print("pCrawler - LLM Exploration Agent")

    print()
    print(f"Starting URL: {args.url}")
    print(f"Seed: {args.seed}")

    for index, state in enumerate(states, start=1):
        print()
        print(f"State {index}: {state['heading']}")
        print(f"Path: {state['path']}")
        print(f"Canvas events: {len(state['events'])}")

    print()
    print(f"States discovered: {len(states)}")
    print(f"Expansions attempted: {expansions_attempted}")
    print(f"States expanded: {states_expanded}")
    print(f"Candidate transitions discovered: {candidate_transitions_discovered}")
    print(f"Executed transitions: {transitions_attempted}")
    print(f"Monitored API events: {api_events_observed}")
    print(f"Event discovered: {first_event_path is not None}")
    print(f"First event path: {first_event_path}")
    print(f"First event expansion: {first_event_expansion}")
    print(f"Time to first event: {time_to_first_event_seconds}")
    print(f"Elapsed wall-clock time: {elapsed_seconds:.3f} seconds")
    print(f"Stop reason: {stop_reason}")
    print(f"Evidence saved: {output_path}")


if __name__ == "__main__":
    main()
