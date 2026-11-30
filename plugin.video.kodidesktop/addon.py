# -*- coding: utf-8 -*-
# zusatzmetall | IT('s) Possible
# 2026.11.14
import os
import sys
import json
import time
import xbmc
import xbmcgui
import xbmcaddon
import xbmcvfs
import xbmcplugin
from urllib.parse import parse_qsl

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
ADDON_NAME = ADDON.getAddonInfo('name')
ADDON_PATH = ADDON.getAddonInfo('path')
REAL_PATH = xbmcvfs.translatePath(ADDON_PATH)
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
MEDIA_PATH = os.path.join(REAL_PATH, 'resources', 'skins', 'Default', 'media')
STATE_PATH = os.path.join(PROFILE, 'state.json')

with open(os.path.join(REAL_PATH, 'pages.json'), 'r', encoding='utf-8') as f:
    CONFIG = json.load(f)

OPTS = CONFIG.get('opts', {})
PAGES = dict((p['id'], p) for p in CONFIG.get('pages', []))
ACTIONS = CONFIG.get('actions', {})
LISTS = CONFIG.get('lists', {})
SWITCHES = CONFIG.get('switches', {})
KEYS = CONFIG.get('keys', {})
CLOSE_CMDS = tuple(c.lower() for c in CONFIG.get('close', []))
NO_RETURN = tuple(c.lower() for c in CONFIG.get('noreturn', []))
ROOT = CONFIG.get('start') or (CONFIG['pages'][0]['id'] if CONFIG.get('pages') else None)
HOMES = set()


def is_home(page_id):
    return page_id == ROOT or page_id in HOMES
HOME_ID = 10000
HOME = xbmcgui.Window(HOME_ID)
RUN_KEY = 'kfe.run.' + ADDON_ID
TOKEN = '%.6f' % time.time()
BACK_ACTIONS = (10, 92)
ACTION_RIGHT_CLICK = 101
ACTION_CONTEXT = 117
DIR_WINDOWS = {'music': 'Music', 'pictures': 'Pictures', 'programs': 'Programs'}
NAV_PROPS = ['title', 'thumbnail', 'art', 'plot']
PENDING = {}


def log(msg, level=None):
    if level is None:
        level = xbmc.LOGINFO if OPTS.get('debug') else xbmc.LOGDEBUG
    xbmc.log('[%s] %s' % (ADDON_NAME, msg), level)


def notify(msg, icon=xbmcgui.NOTIFICATION_INFO, ms=4000):
    xbmcgui.Dialog().notification(ADDON_NAME, msg, icon, ms)


def load_state():
    try:
        with open(STATE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


STATE = load_state()


def save_state():
    try:
        if not os.path.isdir(PROFILE):
            os.makedirs(PROFILE)
        with open(STATE_PATH, 'w', encoding='utf-8') as f:
            json.dump(STATE, f)
    except Exception as exc:
        log('Zustand nicht gespeichert: %s' % exc, xbmc.LOGWARNING)


def rpc(method, params, quiet=False):
    req = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    level = xbmc.LOGDEBUG if quiet else xbmc.LOGWARNING
    try:
        res = json.loads(xbmc.executeJSONRPC(json.dumps(req)))
    except Exception as exc:
        log('JSON-RPC %s: %s' % (method, exc), level)
        return None
    if not isinstance(res, dict) or 'error' in res:
        log('JSON-RPC %s: %s' % (method, res), level)
        return None
    return res.get('result')


_NO_GLYPH = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0xFE00, 0xFE0F), (0x200D, 0x200D), (0x20E3, 0x20E3), (0xE0000, 0xE007F))


def clean_label(s):
    if not isinstance(s, str):
        return s
    t = ''.join(ch for ch in s if not any(a <= ord(ch) <= b for a, b in _NO_GLYPH))
    while '  ' in t:
        t = t.replace('  ', ' ')
    t = t.strip()
    return t or s


def fix_url(u):
    if not isinstance(u, str):
        return u
    s = u.strip().strip('"')
    for _ in range(3):
        low = s.lower()
        if '&amp;' in low or '&#38;' in low or '&#038;' in low:
            for bad in ('&amp;', '&AMP;', '&Amp;', '&#38;', '&#038;'):
                s = s.replace(bad, '&')
        else:
            break
    if s.lower().startswith(('plugin%3a', 'special%3a', 'videodb%3a', 'musicdb%3a', 'smb%3a', 'nfs%3a', 'http%3a', 'https%3a', 'addons%3a')):
        from urllib.parse import unquote
        s = unquote(s)
    return s


def url_key(u):
    from urllib.parse import urlsplit, parse_qsl
    s = fix_url(u or '')
    try:
        parts = urlsplit(s)
        return (parts.scheme.lower(), parts.netloc.lower(), parts.path, tuple(sorted(parse_qsl(parts.query, keep_blank_values=True))))
    except Exception:
        return s


WIDGET_PROPS = ['title', 'thumbnail', 'art', 'year', 'rating', 'plot', 'runtime', 'genre',
                'season', 'episode', 'showtitle', 'artist', 'resume']


def is_episode(it):
    try:
        return int(it.get('episode') or -1) > 0
    except (TypeError, ValueError):
        return False


def widget_art(it, style):
    art = it.get('art') or {}
    if style == 'land':
        keys = ('landscape', 'thumb', 'fanart', 'tvshow.fanart') if is_episode(it) else ('landscape', 'fanart', 'tvshow.fanart', 'thumb')
    elif style in ('square', 'list'):
        keys = ('thumb', 'poster', 'icon')
    else:
        keys = ('poster', 'tvshow.poster', 'season.poster', 'thumb')
    for key in keys:
        if art.get(key):
            return art[key]
    return it.get('thumbnail') or art.get('icon') or ''


def episode_code(it):
    try:
        return 'S%02dE%02d' % (max(0, int(it.get('season') or 0)), int(it.get('episode') or 0))
    except (TypeError, ValueError):
        return ''


def widget_meta(it):
    parts = []
    if is_episode(it):
        show = it.get('showtitle') or ''
        code = episode_code(it)
        parts.append(('%s · %s' % (show, code)) if show else code)
    artist = it.get('artist')
    if artist:
        parts.append(', '.join(artist) if isinstance(artist, list) else str(artist))
    if it.get('year'):
        parts.append(str(it.get('year')))
    try:
        rating = float(it.get('rating') or 0)
    except (TypeError, ValueError):
        rating = 0
    if rating > 0:
        parts.append(('★ %.1f' % rating).replace('.', ','))
    try:
        runtime = int(it.get('runtime') or 0)
    except (TypeError, ValueError):
        runtime = 0
    if runtime >= 60:
        parts.append('%d Min.' % (runtime // 60))
    genre = it.get('genre')
    if genre:
        parts.append(', '.join(genre[:2]) if isinstance(genre, list) else str(genre))
    resume = it.get('resume') or {}
    try:
        pos, total = float(resume.get('position') or 0), float(resume.get('total') or 0)
        if pos > 0 and total > 0:
            parts.append('%d %% gesehen' % int(pos * 100 / total))
    except (TypeError, ValueError, AttributeError):
        pass
    return ' · '.join(parts)


def needs_close(cmd):
    return bool(CLOSE_CMDS) and cmd.strip().lower().startswith(CLOSE_CMDS)


def no_return(cmd):
    c = cmd.strip().lower().replace(' ', '')
    return bool(NO_RETURN) and c.startswith(NO_RETURN)


def still_ours():
    return HOME.getProperty(RUN_KEY) == TOKEN


def modal_open():
    return xbmc.getCondVisibility('System.HasActiveModalDialog')


def go_home(wait=True):
    if xbmcgui.getCurrentWindowId() == HOME_ID:
        return
    log('Wechsle zur Kodi-Startseite')
    xbmc.executebuiltin('ReplaceWindow(home)')
    if not wait:
        return
    monitor = xbmc.Monitor()
    for _ in range(60):
        if xbmcgui.getCurrentWindowId() == HOME_ID or monitor.waitForAbort(0.05):
            break


def wait_return(base):
    monitor = xbmc.Monitor()
    away = False
    for _ in range(80):
        if monitor.waitForAbort(0.05) or not still_ours():
            return False
        if xbmcgui.getCurrentWindowId() != base or modal_open():
            away = True
            break
    while away:
        if monitor.waitForAbort(0.25) or not still_ours():
            return False
        if xbmcgui.getCurrentWindowId() == base and not modal_open():
            if monitor.waitForAbort(0.4) or not still_ours():
                return False
            away = xbmcgui.getCurrentWindowId() != base or modal_open()
    return True


def apply_flags():
    for name, on in STATE.get('flags', {}).items():
        if on:
            HOME.setProperty(name, '1')
        else:
            HOME.clearProperty(name)


def switch_get(sw):
    mode, key = sw.get('m'), sw.get('k', '')
    if mode == 'addon':
        try:
            return ADDON.getSettingBool(key)
        except Exception:
            return ADDON.getSetting(key) == 'true'
    if mode == 'kodi':
        res = rpc('Settings.GetSettingValue', {'setting': key})
        return bool(res and res.get('value'))
    return bool(STATE.get('flags', {}).get(key))


def switch_set(sw, on):
    mode, key = sw.get('m'), sw.get('k', '')
    if mode == 'addon':
        try:
            ADDON.setSettingBool(key, on)
        except Exception:
            ADDON.setSetting(key, 'true' if on else 'false')
    elif mode == 'kodi':
        if rpc('Settings.SetSettingValue', {'setting': key, 'value': on}) is None:
            notify('Kodi-Einstellung %s nicht änderbar' % key, xbmcgui.NOTIFICATION_WARNING)
    else:
        STATE.setdefault('flags', {})[key] = on
        save_state()
        if on:
            HOME.setProperty(key, '1')
        else:
            HOME.clearProperty(key)
    log('Schalter %s (%s) = %s' % (key, mode, on))
    cmd = sw.get('on' if on else 'off')
    if cmd:
        xbmc.executebuiltin(cmd)


_HOOKS = None


def hooks():
    global _HOOKS
    if _HOOKS is None:
        _HOOKS = False
        if OPTS.get('hooks'):
            lib = os.path.join(REAL_PATH, 'resources', 'lib')
            if lib not in sys.path:
                sys.path.insert(0, lib)
            try:
                import custom
                _HOOKS = custom
            except Exception as exc:
                log('custom.py konnte nicht geladen werden: %s' % exc, xbmc.LOGERROR)
                notify('custom.py hat einen Fehler (siehe Log)', xbmcgui.NOTIFICATION_ERROR)
    return _HOOKS or None


def call_hook(name, required, *args):
    mod = hooks()
    fn = getattr(mod, name, None) if mod else None
    if not callable(fn):
        if required:
            notify('Funktion custom.%s fehlt' % name, xbmcgui.NOTIFICATION_WARNING)
        return None
    try:
        return fn(*args)
    except Exception:
        import traceback
        log('Fehler in custom.%s: %s' % (name, traceback.format_exc()), xbmc.LOGERROR)
        notify('Fehler in custom.%s (siehe Log)' % name, xbmcgui.NOTIFICATION_ERROR)
    return None


def allowed(act):
    pin = act.get('pin')
    if pin:
        code = xbmcgui.Dialog().numeric(0, 'PIN eingeben')
        if code != pin:
            if code:
                notify('Falscher PIN', xbmcgui.NOTIFICATION_WARNING, 3000)
            return False
    ask = act.get('ask')
    if ask and not xbmcgui.Dialog().yesno(ADDON_NAME, ask):
        return False
    return True


def confirm_exit():
    if not OPTS.get('confirm_exit'):
        return True
    return xbmcgui.Dialog().yesno(ADDON_NAME, 'Addon wirklich verlassen?')


LAST_BACK = [0.0]


def leave_ok():
    mode = OPTS.get('back_mode') or 'exit'
    if mode == 'stay':
        notify('Zum Beenden den Beenden-Button nutzen', ms=2500)
        return False
    if mode == 'twice':
        now = time.time()
        if now - LAST_BACK[0] > 2.5:
            LAST_BACK[0] = now
            notify('Zum Verlassen noch einmal Zurück drücken', ms=2500)
            return False
    return confirm_exit()


def fav_page(page_id):
    from urllib.parse import urlencode
    return {'type': 'window', 'window': 'videos', 'windowparameter': 'plugin://%s/?%s' % (ADDON_ID, urlencode({'page': page_id}))}


def fav_browse(path, title, page=None):
    from urllib.parse import urlencode
    target = page or CONFIG.get('browse') or ''
    return {'type': 'window', 'window': 'videos', 'windowparameter': 'plugin://%s/?%s' % (ADDON_ID, urlencode({'page': target, 'path': path, 'title': title or ''}))}


def fav_find(fav):
    res = rpc('Favourites.GetFavourites', {'properties': ['path', 'window', 'windowparameter']}, True) or {}
    want = fav.get('windowparameter') if fav.get('type') == 'window' else fav.get('path')
    for item in res.get('favourites') or []:
        have = item.get('windowparameter') if fav.get('type') == 'window' else item.get('path')
        if have and want and (have.strip('"') == want or url_key(have) == url_key(want)):
            return True
    return False


def fav_toggle(title, thumb, fav):
    params = dict(fav, title=title or ADDON_NAME)
    if thumb:
        params['thumbnail'] = thumb
    there = fav_find(fav)
    if rpc('Favourites.AddFavourite', params) is None:
        notify('Favorit konnte nicht gespeichert werden', xbmcgui.NOTIFICATION_WARNING)
    else:
        notify('Aus den Favoriten entfernt' if there else 'Als Favorit gespeichert: %s' % (title or ''), ms=2500)


def fav_entry(title, thumb, fav, what=None):
    if not fav:
        return None
    there = fav_find(fav)
    text = ('%s aus Favoriten entfernen' if there else '%s als Favorit speichern') % (what or 'Eintrag')
    return (text, lambda: fav_toggle(title, thumb, fav))


def playlist_add(path, media):
    pid = 0 if media == 'music' else 1
    if rpc('Playlist.Add', {'playlistid': pid, 'item': {'file': path}}) is None:
        notify('Konnte nicht zur Wiedergabeliste hinzugefügt werden', xbmcgui.NOTIFICATION_WARNING)
    else:
        notify('Zur Wiedergabeliste hinzugefügt', ms=2000)


def favourites_cmd():
    try:
        major = int(xbmc.getInfoLabel('System.BuildVersion').split('.')[0])
    except Exception:
        major = 20
    return 'ActivateWindow(favouritesbrowser)' if major >= 20 else 'ActivateWindow(favourites)'


class MenuBase(object):
    page_id = None
    result = None

    def onInit(self):
        first = not getattr(self, 'kfe_ready', False)
        lists = LISTS.get(self.page_id, {})
        has_nav = any(isinstance(d, dict) and d.get('nav') for d in lists.values())
        if first:
            self.kfe_ready = True
            self.dirs, self.navs, self.cur, self.keep = {}, {}, {}, {}
            pend = PENDING.pop(self.page_id, None)
            if pend:
                for cid, data in lists.items():
                    if isinstance(data, dict) and data.get('nav'):
                        self.cur[cid] = pend
                        break
        for cid, data in lists.items():
            if not first and isinstance(data, dict) and data.get('nav') and cid in self.dirs:
                continue
            try:
                self.fill_list(cid, data)
            except Exception as exc:
                log('Liste %s: %s' % (cid, exc), xbmc.LOGWARNING)
        for cid, sw in SWITCHES.get(self.page_id, {}).items():
            try:
                self.getControl(int(cid)).setSelected(switch_get(sw))
            except Exception as exc:
                log('Schalter %s: %s' % (cid, exc), xbmc.LOGWARNING)
        page = PAGES.get(self.page_id, {})
        focus = page.get('focus')
        if LISTS.get(self.page_id) and focus and (first or not has_nav):
            order = [focus] + [i for i in page.get('ids', []) if i != focus]
            for cid in order:
                if self.can_focus(cid):
                    try:
                        self.setFocusId(int(cid))
                        break
                    except Exception:
                        pass
        call_hook('on_page', False, self, self.page_id)

    def can_focus(self, cid):
        if str(cid) not in LISTS.get(self.page_id, {}):
            return True
        try:
            return self.getControl(int(cid)).size() > 0
        except Exception:
            return False

    def fill_list(self, cid, data):
        ctl = self.getControl(int(cid))
        ctl.reset()
        if isinstance(data, dict):
            media = data.get('media') or 'video'
            limit = int(data.get('max') or 30)
            widget = bool(data.get('w'))
            style = data.get('style') or 'poster'
            nav = bool(data.get('nav'))
            cur = self.cur.get(cid) if nav else None
            if nav:
                limit = max(limit, 500)
            params = {'directory': fix_url(cur[0] if cur else data.get('dir', '')), 'media': media}
            res = None
            if nav:
                res = rpc('Files.GetDirectory', dict(params, properties=NAV_PROPS + ['customproperties']), True)
                if res is None:
                    res = rpc('Files.GetDirectory', dict(params, properties=NAV_PROPS), True)
            elif widget:
                res = rpc('Files.GetDirectory', dict(params, properties=WIDGET_PROPS, limits={'start': 0, 'end': limit}), True)
                if res is None:
                    res = rpc('Files.GetDirectory', dict(params, properties=WIDGET_PROPS), True)
            if res is None:
                res = rpc('Files.GetDirectory', dict(params, properties=['title', 'thumbnail', 'art']))
            res = res or {}
            rows = []
            for it in (res.get('files') or [])[:limit]:
                label = clean_label(it.get('label') or it.get('title') or '')
                if widget:
                    second = episode_code(it) if is_episode(it) else (str(it.get('year')) if it.get('year') else '')
                    item = xbmcgui.ListItem(label, second)
                    item.setProperty('kfe.meta', widget_meta(it))
                    item.setProperty('kfe.plot', it.get('plot') or '')
                    thumb = widget_art(it, style)
                else:
                    art = it.get('art') or {}
                    thumb = art.get('poster') or art.get('thumb') or art.get('icon') or it.get('thumbnail') or ''
                    item = xbmcgui.ListItem(label)
                    if nav:
                        item.setProperty('kfe.plot', it.get('plot') or '')
                        if it.get('filetype') == 'directory':
                            item.setProperty('kfe.folder', '1')
                        if art.get('fanart'):
                            item.setArt({'fanart': art.get('fanart')})
                if thumb:
                    item.setArt({'thumb': thumb, 'icon': thumb})
                ctl.addItem(item)
                cp = it.get('customproperties')
                playable = None
                if isinstance(cp, dict):
                    playable = str(cp.get('IsPlayable', cp.get('isplayable', ''))).lower() == 'true'
                rows.append((it.get('file', ''), it.get('filetype', 'file'), playable, label))
            self.dirs[cid] = (media, rows)
            if nav:
                self.setProperty('kfe.title', cur[1] if cur else '')
                self.setProperty('kfe.depth', str(len(self.navs.get(cid, []))))
                pos = self.keep.pop(cid, None)
                if pos is not None and 0 <= pos < len(rows):
                    try:
                        ctl.selectItem(pos)
                    except Exception:
                        pass
            return
        for it in data:
            item = xbmcgui.ListItem(it.get('l', ''), it.get('l2', ''))
            thumb = it.get('t') or ''
            if thumb:
                if thumb.startswith('img_'):
                    thumb = os.path.join(MEDIA_PATH, thumb)
                item.setArt({'thumb': thumb, 'icon': thumb})
            ctl.addItem(item)

    def nav_fill(self, cid):
        data = LISTS.get(self.page_id, {}).get(cid) or {}
        xbmc.executebuiltin('ActivateWindow(busydialognocancel)')
        try:
            self.fill_list(cid, data)
        except Exception as exc:
            log('Ordner %s: %s' % (cid, exc), xbmc.LOGWARNING)
        finally:
            xbmc.executebuiltin('Dialog.Close(busydialognocancel)')
        try:
            ctl = self.getControl(int(cid))
            if ctl.size() > 0:
                self.setFocusId(int(cid))
                return True
        except Exception:
            pass
        return False

    def nav_open(self, cid, path, ftype, playable, label, pos):
        if ftype == 'directory':
            self.navs.setdefault(cid, []).append((self.cur.get(cid), pos))
            self.cur[cid] = (path, label)
            if not self.nav_fill(cid):
                prev, ppos = self.navs[cid].pop()
                if prev is None:
                    self.cur.pop(cid, None)
                else:
                    self.cur[cid] = prev
                self.keep[cid] = ppos
                self.nav_fill(cid)
                notify('Dieser Ordner ist leer oder konnte nicht geladen werden', xbmcgui.NOTIFICATION_WARNING, 3000)
            return
        self.keep[cid] = pos
        if playable is False and path.startswith('plugin://'):
            xbmc.executebuiltin('RunPlugin("%s")' % path)
        elif PAGES.get(self.page_id, {}).get('dlg'):
            self.finish(('cmd', 'PlayMedia("%s")' % path))
        else:
            xbmc.executebuiltin('PlayMedia("%s")' % path)

    def nav_up(self):
        navs = getattr(self, 'navs', {})
        try:
            fid = str(self.getFocusId())
        except Exception:
            fid = ''
        order = ([fid] if navs.get(fid) else []) + [c for c in navs if navs.get(c) and c != fid]
        for cid in order:
            prev, pos = navs[cid].pop()
            if prev is None:
                self.cur.pop(cid, None)
            else:
                self.cur[cid] = prev
            self.keep[cid] = pos
            self.nav_fill(cid)
            return True
        return False

    def list_pos(self, control_id):
        try:
            pos = self.getControl(control_id).getSelectedPosition()
            if pos >= 0:
                return pos
        except Exception:
            pass
        try:
            return int(xbmc.getInfoLabel('Container(%d).CurrentItem' % control_id) or 0) - 1
        except ValueError:
            return -1

    def onClick(self, control_id):
        cid = str(control_id)
        sw = SWITCHES.get(self.page_id, {}).get(cid)
        if sw:
            ctl = self.getControl(control_id)
            on = ctl.isSelected()
            if not allowed(sw):
                ctl.setSelected(not on)
                return
            switch_set(sw, on)
            return
        dyn = getattr(self, 'dirs', {}).get(cid)
        if dyn:
            media, rows = dyn
            pos = self.list_pos(control_id)
            if 0 <= pos < len(rows):
                path, ftype, playable, label = rows[pos]
                data = LISTS.get(self.page_id, {}).get(cid)
                if isinstance(data, dict) and data.get('nav'):
                    self.nav_open(cid, path, ftype, playable, label, pos)
                elif ftype == 'directory':
                    self.finish(('cmd', 'ActivateWindow(%s,"%s",return)' % (DIR_WINDOWS.get(media, 'Videos'), path)))
                else:
                    self.finish(('cmd', 'PlayMedia("%s")' % path))
            return
        act = ACTIONS.get(self.page_id, {}).get(cid)
        if act and act.get('k') == 'list':
            items = act.get('items') or []
            pos = self.list_pos(control_id)
            act = items[pos] if 0 <= pos < len(items) else None
        if act:
            self.do(act)

    def do(self, act):
        if not allowed(act):
            return
        kind = act.get('k')
        if kind == 'page':
            self.finish(('page', act.get('v')))
        elif kind in ('back', 'home', 'exit'):
            if kind == 'back' and self.nav_up():
                return
            if kind == 'back' and is_home(self.page_id) and not leave_ok():
                return
            self.finish((kind, None))
        elif kind == 'browse':
            target = act.get('p') or CONFIG.get('browse')
            if target not in PAGES:
                self.run_cmd('ActivateWindow(Videos,"%s",return)' % fix_url(act.get('v', '')))
                return
            PENDING[target] = (fix_url(act.get('v', '')), act.get('l', ''))
            self.finish(('page', target))
        elif kind == 'py':
            if not hooks():
                notify('Python-Hooks sind ausgeschaltet', xbmcgui.NOTIFICATION_WARNING)
                return
            self.handle_return(call_hook(act.get('f', ''), True, self))
        elif kind == 'cmd':
            self.run_cmd(act.get('c', ''), act.get('close'))

    def open_settings(self):
        mod = hooks()
        if mod and callable(getattr(mod, 'open_settings', None)):
            self.handle_return(call_hook('open_settings', False, self))
        else:
            xbmc.executebuiltin('Addon.OpenSettings(%s)' % ADDON_ID)

    def run_cmd(self, cmd, close=None):
        if not cmd:
            return
        if close is None:
            close = needs_close(cmd)
        if close:
            self.finish(('cmd', cmd))
        else:
            xbmc.executebuiltin(cmd)

    def handle_return(self, ret):
        if not ret or not isinstance(ret, str):
            return
        if ret in ('back', 'home', 'exit'):
            self.finish((ret, None))
        elif ret.startswith('page:'):
            self.finish(('page', ret[5:]))
        elif ret.startswith('swap:'):
            self.finish(('swap', ret[5:]))
        elif ret.startswith('browse:'):
            parts = ret[7:].split('@@')
            self.do({'k': 'browse', 'v': parts[0], 'p': (parts[2] if len(parts) > 2 and parts[2] else CONFIG.get('browse')) or '', 'l': parts[1] if len(parts) > 1 else ''})
        elif ret.startswith('py:') and hooks():
            self.handle_return(call_hook(ret[3:].strip(), True, self))
        else:
            self.run_cmd(ret)

    def onAction(self, action):
        aid = action.getId()
        try:
            code = action.getButtonCode()
        except Exception:
            code = 1
        skip = getattr(self, 'rc_skip', False)
        self.rc_skip = False
        if aid == ACTION_RIGHT_CLICK:
            self.cancel_back()
            if not skip:
                self.context()
            return
        act = KEYS.get(str(aid))
        if act:
            self.do(act)
            return
        if aid == ACTION_CONTEXT:
            self.cancel_back()
            if code == 0 and self.focus_is_list():
                self.rc_skip = True
            self.context()
            return
        if aid in BACK_ACTIONS:
            if aid == 10 and code == 0:
                self.defer_back()
                return
            self.back_now()

    def back_now(self):
        self.back_timer = None
        if self.nav_up():
            return
        if is_home(self.page_id) and not leave_ok():
            return
        self.finish(None)

    def defer_back(self):
        import threading
        self.cancel_back()
        timer = threading.Timer(0.4, self.back_now)
        timer.daemon = True
        self.back_timer = timer
        timer.start()

    def cancel_back(self):
        timer = getattr(self, 'back_timer', None)
        if timer:
            timer.cancel()
        self.back_timer = None

    def focus_is_list(self):
        try:
            fid = str(self.getFocusId())
        except Exception:
            return False
        if fid in LISTS.get(self.page_id, {}):
            return True
        return (ACTIONS.get(self.page_id, {}).get(fid) or {}).get('k') == 'list'

    def context(self):
        if not OPTS.get('ctx', True):
            return
        try:
            fid = str(self.getFocusId())
        except Exception:
            fid = ''
        entries = []
        info = {'page': self.page_id, 'control': fid, 'label': '', 'path': '', 'folder': False}
        dyn = getattr(self, 'dirs', {}).get(fid)
        if dyn:
            media, rows = dyn
            pos = self.list_pos(int(fid))
            if 0 <= pos < len(rows):
                path, ftype, playable, label = rows[pos]
                thumb, plot = '', ''
                try:
                    li = self.getControl(int(fid)).getListItem(pos)
                    thumb = li.getArt('thumb') or ''
                    plot = li.getProperty('kfe.plot') or ''
                except Exception:
                    pass
                folder = ftype == 'directory'
                info.update(label=label, path=path, folder=folder, thumb=thumb)
                data = LISTS.get(self.page_id, {}).get(fid) or {}
                win = DIR_WINDOWS.get(media, 'Videos')
                if folder:
                    entries.append(('Öffnen', lambda: self.onClick(int(fid))))
                    if data.get('nav') and CONFIG.get('browse') and OPTS.get('deeplinks'):
                        fav = fav_browse(path, label)
                        entries.append(fav_entry(label, thumb, fav))
                    else:
                        entries.append(fav_entry(label, thumb, {'type': 'window', 'window': win.lower(), 'windowparameter': path}))
                    entries.append(('In Kodis eigener Ansicht öffnen', lambda: self.finish(('cmd', 'ActivateWindow(%s,"%s",return)' % (win, path)))))
                elif playable is False:
                    entries.append(('Ausführen', lambda: self.onClick(int(fid))))
                else:
                    entries.append(('Abspielen', lambda: self.onClick(int(fid))))
                    entries.append(('Zur Wiedergabeliste hinzufügen', lambda: playlist_add(path, media)))
                    entries.append(fav_entry(label, thumb, {'type': 'media', 'path': path}))
                if plot:
                    entries.append(('Beschreibung anzeigen', lambda: xbmcgui.Dialog().textviewer(label, plot)))
        else:
            act = ACTIONS.get(self.page_id, {}).get(fid)
            label = ''
            if act and act.get('k') == 'list':
                pos = self.list_pos(int(fid))
                items = act.get('items') or []
                act = items[pos] if 0 <= pos < len(items) else None
                try:
                    label = self.getControl(int(fid)).getListItem(pos).getLabel()
                except Exception:
                    pass
            elif act:
                try:
                    label = self.getControl(int(fid)).getLabel()
                except Exception:
                    pass
            if act:
                info['label'] = label
                entries.append(('Ausführen', lambda: self.do(act)))
                kind = act.get('k')
                if kind == 'page' and act.get('v') in PAGES and OPTS.get('deeplinks'):
                    target = act.get('v')
                    entries.append(fav_entry(label or PAGES[target].get('name', ''), '', fav_page(target)))
                elif kind == 'browse' and OPTS.get('deeplinks') and (act.get('p') or CONFIG.get('browse')):
                    entries.append(fav_entry(label or act.get('l') or 'Ordner', '', fav_browse(act.get('v', ''), act.get('l') or label, act.get('p'))))
                elif kind == 'cmd' and act.get('c', '').lower().startswith('playmedia('):
                    media_path = act.get('c', '')[10:].rstrip(')').strip('"')
                    entries.append(fav_entry(label or 'Video', '', {'type': 'media', 'path': media_path}))
        if OPTS.get('deeplinks'):
            name = PAGES.get(self.page_id, {}).get('name', '')
            entries.append(fav_entry('%s - %s' % (ADDON_NAME, name) if not is_home(self.page_id) else ADDON_NAME, '', fav_page(self.page_id), 'Dieses Menü'))
        entries.append(('Kodi-Favoriten öffnen', lambda: self.run_cmd(favourites_cmd())))
        if os.path.exists(os.path.join(REAL_PATH, 'resources', 'settings.xml')):
            entries.append(('Einstellungen dieses Addons', lambda: self.open_settings()))
        extra = call_hook('kontextmenue', False, self, info) if hooks() else None
        if isinstance(extra, (list, tuple)):
            for ent in extra:
                if isinstance(ent, (list, tuple)) and len(ent) == 2 and ent[0]:
                    entries.append((str(ent[0]), (lambda v=ent[1]: self.handle_return(v))))
        entries = [e for e in entries if e]
        if not entries:
            return
        pick = xbmcgui.Dialog().contextmenu([e[0] for e in entries])
        if 0 <= pick < len(entries):
            try:
                entries[pick][1]()
            except Exception as exc:
                log('Kontextmenü: %s' % exc, xbmc.LOGWARNING)

    def finish(self, result):
        self.result = result
        self.close()


class MenuWindow(MenuBase, xbmcgui.WindowXML):
    pass


class MenuDialog(MenuBase, xbmcgui.WindowXMLDialog):
    pass


def open_page(page_id):
    page = PAGES[page_id]
    cls = MenuDialog if page.get('dlg') else MenuWindow
    log('Öffne Seite %s (%s)' % (page.get('name'), page.get('file')))
    win = cls(page.get('file', 'home.xml'), ADDON_PATH, 'Default', '1080i')
    win.page_id = page_id
    win.result = None
    win.doModal()
    result = win.result
    del win
    return result


def run(stack, base):
    monitor = xbmc.Monitor()
    while stack and not monitor.abortRequested():
        page_id = stack[-1]
        if page_id not in PAGES:
            stack.pop()
            continue
        if OPTS.get('remember'):
            STATE['last'] = page_id
            save_state()
        result = open_page(page_id)
        kind = result[0] if result else None
        if kind is None or kind == 'back':
            stack.pop()
        elif kind == 'home':
            del stack[1:]
        elif kind == 'exit':
            return None, True
        elif kind == 'swap':
            if result[1] in PAGES:
                stack[:] = [result[1]]
                HOMES.add(result[1])
        elif kind == 'page':
            target = result[1]
            if target not in PAGES:
                continue
            if target in stack:
                del stack[stack.index(target) + 1:]
            else:
                stack.append(target)
        elif kind == 'cmd':
            cmd = result[1]
            if not OPTS.get('return_menu') or no_return(cmd):
                return cmd, False
            log('Führe aus, danach zurück ins Menü: %s' % cmd)
            xbmc.sleep(100)
            xbmc.executebuiltin(cmd)
            if not wait_return(base):
                return None, False
    return None, not monitor.abortRequested()


def start_stack():
    stack = [ROOT]
    if hooks():
        alt = call_hook('start_page', False)
        if isinstance(alt, str) and alt in PAGES:
            stack = [alt]
    target = None
    if OPTS.get('deeplinks') and len(sys.argv) > 2 and sys.argv[2]:
        params = dict(parse_qsl(fix_url(sys.argv[2].lstrip('?'))))
        target = params.get('page')
        if target and target not in PAGES:
            for p in PAGES.values():
                if p.get('name', '').lower() == target.lower():
                    target = p['id']
                    break
        if target in PAGES and params.get('path'):
            PENDING[target] = (fix_url(params.get('path')), params.get('title', ''))
    if not target and OPTS.get('remember'):
        target = STATE.get('last')
    HOMES.add(stack[0])
    if target in PAGES and target != stack[0]:
        stack.append(target)
    return stack


def bgm_start():
    src = OPTS.get('bgm') or ''
    if not src:
        return ''
    path = src if ('://' in src or src.startswith('special:')) else os.path.join(REAL_PATH, src)
    player = xbmc.Player()
    if OPTS.get('bgm_idle') and player.isPlaying():
        return ''
    player.play(path)
    return path


def bgm_stop(path):
    if not path or not OPTS.get('bgm_stop'):
        return
    player = xbmc.Player()
    try:
        if player.isPlayingAudio():
            now = player.getPlayingFile()
            if now == path or os.path.basename(now) == os.path.basename(path):
                player.stop()
    except Exception:
        pass


def _boot_vt(v):
    import re
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r'[.\-+_]', str(v or '0')))


def ensure_bundles():
    import os
    import re
    import json
    import shutil
    import zipfile
    import xbmc
    import xbmcgui
    import xbmcvfs
    import xbmcaddon
    try:
        base_path = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo('path'))
        with open(os.path.join(base_path, 'pages.json'), 'r', encoding='utf-8') as fh:
            items = json.load(fh).get('bundles') or []
    except Exception:
        return False
    if not items:
        return False
    addons_dir = xbmcvfs.translatePath('special://home/addons/')
    mine = set(str(b.get('id')) for b in items)
    changed = []
    for b in items:
        aid = str(b.get('id') or '')
        if not re.match(r'^[A-Za-z0-9_.\-]+$', aid):
            continue
        zpath = os.path.join(base_path, str(b.get('zip') or ''))
        target = os.path.join(addons_dir, aid)
        have = ''
        try:
            with open(os.path.join(target, 'addon.xml'), 'r', encoding='utf-8') as fh:
                m = re.search(r'<addon[^>]*\sversion="([^"]+)"', fh.read())
                have = m.group(1) if m else ''
        except Exception:
            pass
        if have and _boot_vt(b.get('ver')) <= _boot_vt(have):
            continue
        if not os.path.isfile(zpath):
            xbmc.log('[Bundles] ZIP fehlt: %s' % zpath, xbmc.LOGWARNING)
            continue
        try:
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
                axs = sorted([n for n in names if n == 'addon.xml' or n.endswith('/addon.xml')], key=lambda n: n.count('/'))
                if not axs:
                    continue
                prefix = axs[0][:-len('addon.xml')]
                if have and os.path.isdir(target):
                    shutil.rmtree(target, ignore_errors=True)
                root = os.path.normpath(target) + os.sep
                for n in names:
                    if not n.startswith(prefix) or n.endswith('/'):
                        continue
                    dest = os.path.normpath(os.path.join(target, n[len(prefix):]))
                    if not dest.startswith(root):
                        continue
                    folder = os.path.dirname(dest)
                    if not os.path.isdir(folder):
                        os.makedirs(folder)
                    with z.open(n) as src, open(dest, 'wb') as out:
                        shutil.copyfileobj(src, out)
            changed.append(aid)
            xbmc.log('[Bundles] %s %s entpackt' % (aid, b.get('ver')), xbmc.LOGINFO)
        except Exception as exc:
            xbmc.log('[Bundles] %s konnte nicht entpackt werden: %s' % (aid, exc), xbmc.LOGERROR)
    if not changed:
        return False
    xbmc.executebuiltin('UpdateLocalAddons')
    xbmc.sleep(1500)
    for aid in changed:
        for _ in range(4):
            req = {'jsonrpc': '2.0', 'id': 1, 'method': 'Addons.SetAddonEnabled', 'params': {'addonid': aid, 'enabled': True}}
            try:
                res = json.loads(xbmc.executeJSONRPC(json.dumps(req)))
                if 'error' not in res:
                    break
            except Exception:
                pass
            xbmc.sleep(1000)
    for b in items:
        for dep in b.get('deps') or []:
            if dep not in mine and not xbmc.getCondVisibility('System.HasAddon(%s)' % dep):
                xbmc.executebuiltin('InstallAddon(%s)' % dep)
                xbmc.sleep(800)
    xbmcgui.Dialog().notification('Addons eingerichtet', ', '.join(changed), xbmcgui.NOTIFICATION_INFO, 5000)
    return True



def main():
    handle = -1
    if len(sys.argv) > 1 and sys.argv[1].lstrip('-').isdigit():
        handle = int(sys.argv[1])
    if handle >= 0:
        xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)
    if not ROOT:
        notify('Keine Seiten gefunden', xbmcgui.NOTIFICATION_ERROR)
        return
    HOME.setProperty(RUN_KEY, TOKEN)
    if handle >= 0 and OPTS.get('home_exit'):
        go_home()
    apply_flags()
    try:
        ensure_bundles()
    except Exception as exc:
        log('Bundles: %s' % exc, xbmc.LOGWARNING)
    call_hook('on_start', False)
    welcome = CONFIG.get('welcome')
    if welcome:
        notify(welcome)
    music = bgm_start()
    pending, home = None, False
    try:
        pending, home = run(start_stack(), xbmcgui.getCurrentWindowId())
    except Exception as exc:
        log('Fehler beim Anzeigen des Menüs: %s' % exc, xbmc.LOGERROR)
        notify('Menü konnte nicht geladen werden', xbmcgui.NOTIFICATION_ERROR, 5000)
    bgm_stop(music)
    call_hook('on_exit', False)
    if still_ours():
        HOME.clearProperty(RUN_KEY)
    if pending:
        xbmc.sleep(150)
        xbmc.executebuiltin(pending)
    elif home and OPTS.get('home_exit'):
        go_home(False)


if __name__ == '__main__':
    main()
