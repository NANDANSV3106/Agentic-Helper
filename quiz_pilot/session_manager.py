"""Account session control: Coursera logout (2026-12-03).

The user asked for a logout step: when a course completes, the agent
asks whether to log out; with multiple accounts, it logs out and the
next account logs in. The agent NEVER handles passwords - the user
logs in themselves in the visible browser. This module only logs OUT:

1. UI logout first (profile menu -> Log out) - the proper server-side
   logout.
2. Verify the page really shows a logged-out state.
3. If the UI path does not confirm, clear Coursera cookies via the
   browser context (selector-independent, deterministic), reload,
   and verify again.

The result is honest either way: logged_out is True only when the
logged-out state was actually observed on the page.
"""
from typing import Any, Dict

LOGOUT_JS = """async () => {
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  const avatar = document.querySelector(
    '[data-e2e="profile-avatar"], [data-testid="profile-avatar"], ' +
    '[data-e2e="user-profile-dropdown"], [data-testid="user-profile-dropdown"], ' +
    'button[aria-label*="profile" i], button[aria-label*="account" i]'
  );
  if (!avatar) return 'no-avatar';
  avatar.click();
  await sleep(600);
  const items = [...document.querySelectorAll('a, button, [role="menuitem"]')];
  const logout = items.find(el => /^(log ?out|sign ?out)$/i.test((el.innerText || '').trim()));
  if (!logout) return 'menu-opened-no-logout';
  logout.click();
  await sleep(800);
  return 'clicked';
}"""

LOGGED_OUT_CHECK_JS = """() => {
  const avatar = document.querySelector(
    '[data-e2e="profile-avatar"], [data-testid="profile-avatar"], ' +
    '[data-e2e="user-profile-dropdown"], [data-testid="user-profile-dropdown"]'
  );
  if (avatar) return false;
  const loginBtn = [...document.querySelectorAll('a, button')].some(
    el => /^(log ?in|join for free)$/i.test((el.innerText || '').trim())
  );
  return loginBtn || /authMode=login|\\/login/.test(location.href);
}"""


async def _is_logged_out(page) -> bool:
    try:
        return bool(await page.evaluate(LOGGED_OUT_CHECK_JS))
    except Exception:
        return False


async def _clear_coursera_cookies(page) -> bool:
    """Clears Coursera cookies via the page's browser context (the
    deterministic fallback). Returns True if the clear call ran."""
    try:
        context = page.context
    except Exception:
        return False
    try:
        await context.clear_cookies(domain="coursera.org")
        return True
    except TypeError:
        # Older Playwright without the domain filter: clear all. The
        # agent's Chrome profile is dedicated, so this only ends its
        # own logins - exactly what an account switch needs.
        try:
            await context.clear_cookies()
            return True
        except Exception:
            return False
    except Exception:
        return False


async def logout_coursera(page) -> Dict[str, Any]:
    """Logs the browser out of Coursera. Honest result: logged_out is
    True only when the logged-out state was actually observed."""
    try:
        outcome = await page.evaluate(LOGOUT_JS)
        detail = f"ui:{outcome}"
    except Exception as e:
        detail = f"ui-error:{e}"
    await page.wait_for_timeout(600)
    if await _is_logged_out(page):
        return {"logged_out": True, "via": "ui", "detail": detail}

    cleared = await _clear_coursera_cookies(page)
    detail = f"{detail};cookies:{'cleared' if cleared else 'failed'}"
    if cleared:
        try:
            await page.reload()
        except Exception:
            pass
        await page.wait_for_timeout(600)
        if await _is_logged_out(page):
            return {"logged_out": True, "via": "cookies", "detail": detail}

    return {
        "logged_out": False,
        "via": None,
        "detail": detail,
        "error": ("Could not confirm the browser is logged out. Ask the user to "
                  "log out in the browser window, then call logout again."),
    }
