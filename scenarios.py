from __future__ import annotations

import base64
import json
import os
import time
from typing import Any, Dict, Tuple

import winapi


TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Capture screen and return current view with cursor visible.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_mouse",
            "description": "Move mouse using normalized coordinates 0..1000 relative to the screenshot.",
            "parameters": {
                "type": "object",
                "properties": {"x": {"type": "number"}, "y": {"type": "number"}},
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "click_mouse",
            "description": "Left click at current cursor position.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Type text into the focused control.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scroll_down",
            "description": "Scroll down by one notch.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


def _ok_payload(extra: Dict[str, Any] | None = None) -> str:
    d: Dict[str, Any] = {"ok": True}
    if extra:
        d.update(extra)
    return json.dumps(d, ensure_ascii=True, separators=(",", ":"))


def _err_payload(error_type: str, message: str) -> str:
    return json.dumps(
        {"ok": False, "error": {"type": error_type, "message": message}},
        ensure_ascii=True,
        separators=(",", ":")),


def _parse_args(arg_str: Any) -> Tuple[Dict[str, Any] | None, str | None]:
    if arg_str is None:
        return {}, None
    if isinstance(arg_str, dict):
        return arg_str, None
    if not isinstance(arg_str, str):
        return None, _err_payload("invalid_arguments", "arguments must be a JSON string or object")
    try:
        val = json.loads(arg_str) if arg_str else {}
    except json.JSONDecodeError as e:
        return None, _err_payload("invalid_arguments", f"JSON decode error: {e.msg}")
    if not isinstance(val, dict):
        return None, _err_payload("invalid_arguments", "arguments must decode to an object")
    return val, None


def _parse_xy(arg_str: Any) -> Tuple[float | None, float | None, str | None]:
    args, err = _parse_args(arg_str)
    if err is not None:
        return None, None, err
    if "x" not in args or "y" not in args:
        return None, None, _err_payload("invalid_arguments", "missing x or y")
    try:
        x = float(args["x"])
        y = float(args["y"])
    except (TypeError, ValueError):
        return None, None, _err_payload("invalid_arguments", "x and y must be numbers")
    if x < 0.0:
        x = 0.0
    elif x > 1000.0:
        x = 1000.0
    if y < 0.0:
        y = 0.0
    elif y > 1000.0:
        y = 1000.0
    return x, y, None


def _parse_text(arg_str: Any) -> Tuple[str | None, str | None]:
    args, err = _parse_args(arg_str)
    if err is not None:
        return None, err
    if "text" not in args:
        return "", None
    t = "" if args["text"] is None else str(args["text"])
    t = t.encode("ascii", "ignore").decode("ascii")
    return t, None


def execute_tool(
    tool_name: str,
    arg_str: Any,
    call_id: str,
    dump_cfg: Dict[str, Any]
) -> Tuple[Dict[str, Any], Dict[str, Any] | None]:
    if tool_name == "take_screenshot":
        png_bytes, screen_w, screen_h = winapi.capture_screenshot_png(
            dump_cfg["target_w"],
            dump_cfg["target_h"]
        )

        fn = os.path.join(
            dump_cfg["dump_dir"],
            f"{dump_cfg['dump_prefix']}{dump_cfg['dump_idx']:04d}.png"
        )
        with open(fn, "wb") as f:
            f.write(png_bytes)

        dump_cfg["dump_idx"] += 1

        b64 = base64.b64encode(png_bytes).decode("ascii")

        tool_msg = {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _ok_payload({"file": fn}),
        }

        user_msg = {
            "role": "user",
            "content": [
                {"type": "text", "text": f"captured image data"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
            ],
        }

        return tool_msg, user_msg

    elif tool_name == "move_mouse":
        x, y, err = _parse_xy(arg_str)
        if err is not None:
            return {
                "role": "tool",
                "tool_call_id": call_id,
                "name": tool_name,
                "content": err
            }, None

        winapi.move_mouse_norm(x, y)
        time.sleep(0.06)

        # return {
            # "role": "tool",
            # "tool_call_id": call_id,
            # "name": tool_name,
            # "content": _ok_payload({"x": x, "y": y})
        # }, None

        # === FINAL FIX: Remove coordinate echo from move_mouse response ===
        # The model was using the returned {"x":..., "y":...} as textual proof of success,
        # allowing it to skip visual verification even when it had an initial screenshot.
        # By returning only {"ok":true}, there is no textual confirmation of the new position.
        # The model must now take_screenshot after moving to visually confirm the cursor
        # is truly at the target (e.g., left center or top center).
        # This fully enforces the observe-act-observe loop for mouse tasks.
        # Combined with the initial screenshot fix, this solves both blind guessing
        # and premature completion.
        # No impact on other tools (they already return only {"ok":true}).
        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _ok_payload()  # {"ok":true}
        }, None










    elif tool_name == "click_mouse":
        _, err = _parse_args(arg_str)
        if err is not None:
            return {
                "role": "tool",
                "tool_call_id": call_id,
                "name": tool_name,
                "content": err
            }, None

        winapi.click_mouse()
        time.sleep(0.06)

        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _ok_payload()
        }, None

    elif tool_name == "type_text":
        text, err = _parse_text(arg_str)
        if err is not None:
            return {
                "role": "tool",
                "tool_call_id": call_id,
                "name": tool_name,
                "content": err
            }, None

        winapi.type_text(text or "")
        time.sleep(0.06)

        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _ok_payload()
        }, None

    elif tool_name == "scroll_down":
        _, err = _parse_args(arg_str)
        if err is not None:
            return {
                "role": "tool",
                "tool_call_id": call_id,
                "name": tool_name,
                "content": err
            }, None

        winapi.scroll_down()
        time.sleep(0.06)

        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _ok_payload()
        }, None

    else:
        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": tool_name,
            "content": _err_payload("unknown_tool", tool_name),
        }, None


SYSTEM_PROMPT = (
    "You are an AI controlling a Windows 11 laptop. You interact with the computer exclusively through tool calls.\n"
    "Available tools: take_screenshot, move_mouse, click_mouse, type_text, scroll_down.\n"
    "Core loop: always observe first (take_screenshot), then do exactly ONE tool action, then observe again.\n"
    "Do not give up. Act like a careful human. If something fails or nothing changes, try again or try a different approach.\n"
    "Handle unexpected popups (cookie banners, consent dialogs, modals). If blocked, close the popup or accept/agree.\n"
    "If you get lost, recover like a human: go back, scroll, search within the page, or restart the attempt by returning to a known state.\n"
    "If the mouse cursor is not visible, recover by moving it (for example move_mouse to 500,500) and then take_screenshot again.\n"
    # "Use short reasoning as working memory: before each tool call and before the final answer, include a concise <think>...</think> block.\n"
    # "Each <think> must be short and useful and must include: goal, what changed from last step, next action/check.\n"
    # "Assume only the last 2 <think> blocks will be kept in the conversation, so each <think> must restate essential context briefly.\n"
    "IMPORTANT: ALWAYS put your reasoning in the 'content' field using <think>...</think> tags.\n"
    "NEVER put reasoning or text inside the tool arguments (arguments must be pure JSON with only required parameters).\n"
    "Use short reasoning in <think>...</think> in the content field before each tool call.\n"
    "Each <think> must be concise and include: current goal, what you observed, next planned action.\n"
    "The arguments field must contain ONLY the exact JSON parameters (e.g. {\"x\":500,\"y\":10} for move_mouse).\n"
    "Only answer in plain text when the task is fully complete. Otherwise keep using tools.\n"
    "CRITICAL VERIFICATION RULE: If the task requires confirming a visual change on screen (e.g., menu opened, window appeared, button clicked successfully), "
    "you MUST take a screenshot AFTER the action and visually inspect it to confirm the change occurred. "
    "Never assume success based only on tool 'ok' response. "
    "Do not finish the task until you have screenshot evidence of the expected visual result.\n"
)







SCENARIOS = [
    {
        "name": "Basic cursor observation",
        "task_prompt": "Look at the screen and report the current cursor position and shape."
    },
    {
        "name": "Center screen cursor movement",
        "task_prompt": "Look at the screen, then move the mouse cursor to the center of the screen."
    },
    {
        "name": "Click at current position",
        "task_prompt": "Look at the screen, then perform a click at the current cursor position, then verify the click result."
    },
    {
        "name": "Text typing test",
        "task_prompt": "Look at the screen, click into any focused text input if needed, then type \"hello\"."
    },
    {
        "name": "move mouse to top center",
        "task_prompt": "The only task you have to perform is to: move mouse to the top center of the screen."
    },
    {
        "name": "move mouse to left center",
        "task_prompt": "The only task you have to perform is to: move mouse to the left center of the screen."
    },
    {
        "name": "write dupa",
        "task_prompt": "The only task you have to perform is to: write using keyboard a dupa word."
    },
    {
        "name": "scroll down 4 times",
        "task_prompt": "The only task you have to perform is to: scroll down 4 times."
    },
    {
        "name": "Verify mouse precision - open Start menu",
        "task_prompt": "The only task you have to perform is to: open the Windows Start menu by moving the mouse to the Start button (usually bottom-left in the taskbar) and clicking it. You must confirm the Start menu is open in a screenshot before finishing. Do not finish until you see the Start menu opened."
    },
    {
        "name": "Play Hans Zimmer Kraków 2022 live concert on YouTube",
        "task_prompt": "The only task you have to perform is to: open a web browser, navigate to YouTube, search for Hans Zimmer live concert Kraków (or Cracow) 2022, find a full concert video, and play it. You must take a screenshot after playback starts to confirm the video is playing (look for play button changed to pause, progress bar moving, or audio waveform if visible) before finishing. Do not finish until you have visual evidence that the video is actively playing."
    },
    {
        "name": "Verify mouse precision - target all red circles",
        "task_prompt": "The only task you have to perform is to: moving the mouse to the red circle position and clicking it. You must confirm that you have moved the mouse pointer to the center of a red circle before you click the left mouse button. You are workinginside a Paint application which makes your cursor looking as a small black circle, that is expected. The ultimate goal is to place a black dot permanently in all of the red circles centers, then move mouse to the center of the screen and perform verification that all red circles have a black smaller circle inside of them. Do not finish until you see the final result."
    },
    {
        "name": "Verify mouse precision - target ALL red circles until none remain unmarked",
        "task_prompt": "The only task you have to perform is to: place a permanent black dot exactly in the center of every red circle on the canvas by moving the mouse there and clicking. You are working in Paint, where the cursor appears as a small black circle — that is normal. Before each click, confirm the cursor is centered on a red circle. After each click, take a screenshot and verify a new black dot appeared. Continue this process, systematically checking the entire canvas for any remaining unmarked red circles. Do not finish the task until you have visually confirmed in a final screenshot that absolutely every red circle has a smaller black dot permanently placed in its center — no exceptions, no unmarked circles left anywhere. Only then move the mouse to the screen center and end."
    }
]
