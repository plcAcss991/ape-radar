# -*- coding: utf-8 -*-
"""ApeRadar 启动器（双击运行，无控制台窗口）

- 选一次客户端目录，自动判断服务器（CN360 → 国服，ASIA/EU/NA 按目录名）
- 点「启动」在本机起服务并打开页面
- 关闭这个窗口 = 停止服务、退出程序
- 配置写入同目录 config.json，刷页面不会再丢设置
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import webbrowser

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG_P = os.path.join(ROOT, 'config.json')
LAUNCHER = os.path.join(ROOT, 'tools', 'launcher', 'aperadar.py')
PORT = 8765
URL = 'http://127.0.0.1:%d/ApeRadar-Web.html' % PORT
NO_WINDOW = 0x08000000 if os.name == 'nt' else 0
PROXY = os.path.join(ROOT, 'tools', 'cn_proxy.py')
PROXY_PORT = 8766
REALMS = [('cn', 'CN 国服'), ('asia', 'ASIA 亚服'), ('eu', 'EU 欧服'), ('na', 'NA 美服')]
REALM_LABEL = dict(REALMS)


def load_cfg():
    try:
        with open(CFG_P, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(c):
    tmp = CFG_P + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(c, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CFG_P)


def realm_from_path(path):
    """按客户端目录名判断服务器"""
    s = (path or '').lower()
    if 'cn360' in s or 'wowsgame' in s or 'wargaming_cn' in s:
        return 'cn'
    tokens = [t for t in re.split(r'[\\/_.\- ]+', s) if t]
    if 'asia' in tokens:
        return 'asia'
    if 'eu' in tokens or 'europe' in tokens:
        return 'eu'
    if 'na' in tokens or 'com' in tokens or 'us' in tokens:
        return 'na'
    return 'asia'


def server_up():
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/config' % PORT, timeout=1.5) as r:
            return json.load(r).get('launcher') == 1
    except Exception:
        return False


def port_open(p):
    import socket
    s = socket.socket()
    s.settimeout(0.3)
    try:
        return s.connect_ex(('127.0.0.1', p)) == 0
    finally:
        s.close()


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.proxy = None
        self.cfg = load_cfg()

        root.title('ApeRadar 启动器')
        root.resizable(False, False)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

        pad = {'padx': 10, 'pady': 6}
        frm = ttk.Frame(root)
        frm.grid(row=0, column=0, sticky='nsew', **pad)

        ttk.Label(frm, text='客户端目录').grid(row=0, column=0, sticky='w')
        self.dir_var = tk.StringVar(value=self.cfg.get('game_dir') or '')
        ttk.Entry(frm, textvariable=self.dir_var, width=46).grid(row=0, column=1, columnspan=2, sticky='we', pady=(0, 2))
        ttk.Button(frm, text='浏览…', command=self.browse).grid(row=0, column=3, padx=(6, 0))

        ttk.Label(frm, text='服务器').grid(row=1, column=0, sticky='w', pady=(8, 0))
        self.realm_var = tk.StringVar()
        self.realm_box = ttk.Combobox(frm, textvariable=self.realm_var, state='readonly', width=18,
                                      values=[label for _, label in REALMS])
        self.realm_box.grid(row=1, column=1, sticky='w', pady=(8, 0))
        self.realm_hint = ttk.Label(frm, text='', foreground='#666')
        self.realm_hint.grid(row=1, column=2, columnspan=2, sticky='w', pady=(8, 0))

        ttk.Label(frm, text='application_id').grid(row=2, column=0, sticky='w', pady=(8, 0))
        self.appid_var = tk.StringVar(value=self.cfg.get('app_id') or '')
        ttk.Entry(frm, textvariable=self.appid_var, width=34, show='').grid(row=2, column=1, columnspan=2, sticky='we', pady=(8, 0))
        ttk.Label(frm, text='国服留空', foreground='#888').grid(row=3, column=1, sticky='w')

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=4, sticky='w', pady=(14, 0))
        self.btn_start = ttk.Button(btns, text='启动', command=self.start)
        self.btn_start.pack(side='left')
        self.btn_page = ttk.Button(btns, text='打开页面', command=lambda: webbrowser.open(URL))
        self.btn_page.pack(side='left', padx=6)
        self.btn_stop = ttk.Button(btns, text='停止', command=self.stop, state='disabled')
        self.btn_stop.pack(side='left')

        self.status = tk.StringVar(value='未启动')
        ttk.Label(frm, textvariable=self.status, foreground='#1a7a5a').grid(row=5, column=0, columnspan=4, sticky='w', pady=(12, 0))
        ttk.Label(frm, text='关闭此窗口即停止服务', foreground='#999').grid(row=6, column=0, columnspan=4, sticky='w', pady=(4, 0))

        self.apply_realm(self.cfg.get('realm') or realm_from_path(self.dir_var.get()))
        self.dir_var.trace_add('write', lambda *_: self.auto_realm())

    def auto_realm(self):
        p = self.dir_var.get().strip()
        if not p:
            return
        r = realm_from_path(p)
        self.apply_realm(r)
        self.realm_hint.configure(text='（按目录名自动判断，可手动改）')

    def apply_realm(self, realm):
        if realm not in REALM_LABEL:
            realm = 'asia'
        self.realm_box.set(REALM_LABEL[realm])

    def current_realm(self):
        label = self.realm_var.get()
        for k, v in REALMS:
            if v == label:
                return k
        return 'asia'

    def browse(self):
        p = filedialog.askdirectory(title='选择战舰世界客户端目录',
                                    initialdir=self.dir_var.get() or 'C:\\')
        if not p:
            return
        self.dir_var.set(os.path.normpath(p))
        self.auto_realm()
        self.save()

    def save(self):
        game = self.dir_var.get().strip()
        realm = self.current_realm()
        cfg = dict(self.cfg)
        cfg.update({
            'game_dir': game,
            'replay_dirs': [os.path.join(game, 'replays')] if game else [],
            'realm': realm,
            'app_id': self.appid_var.get().strip(),
            'port': PORT,
            'auto_update_on_start': False,
        })
        try:
            save_cfg(cfg)
            self.cfg = cfg
        except Exception as e:
            messagebox.showerror('保存失败', '写 config.json 失败：\n%s' % e)
            return False
        return True

    def ensure_proxy(self):
        """国服：确保 cn_proxy（8766）在跑；已在跑则复用"""
        if self.current_realm() != 'cn':
            return True
        if port_open(PROXY_PORT):
            return True
        if not os.path.exists(PROXY):
            return False
        try:
            self.proxy = subprocess.Popen([sys.executable, PROXY, str(PROXY_PORT)], cwd=ROOT,
                                          creationflags=NO_WINDOW,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            return False
        for _ in range(24):
            if port_open(PROXY_PORT):
                return True
            if self.proxy.poll() is not None:
                return False
            time.sleep(0.25)
        return port_open(PROXY_PORT)

    def start(self):
        game = self.dir_var.get().strip()
        if not game or not os.path.isdir(game):
            messagebox.showwarning('路径无效', '请先选择战舰世界客户端目录。')
            return
        if not os.path.isdir(os.path.join(game, 'bin')):
            if not messagebox.askyesno('确认路径', '这个目录里没有 bin 文件夹，\n可能不是客户端根目录。仍然继续？'):
                return
        if self.current_realm() != 'cn' and not self.appid_var.get().strip():
            if not messagebox.askyesno('缺少 application_id', '亚服/欧服/美服需要 application_id，\n现在为空，页面将取不到数据。仍然继续？'):
                return
        if not self.save():
            return

        if self.current_realm() == 'cn' and not self.ensure_proxy():
            if not messagebox.askyesno('国服代理未启动',
                                       '国服需要本地 8766 代理才能取战绩。\n'
                                       '代理启动失败，页面仍会打开，但胜率/档案会为空。\n\n继续启动？'):
                self.btn_start.configure(state='normal')
                return

        if server_up():
            self.status.set('服务已在运行，直接打开页面')
            webbrowser.open(URL)
            self.btn_stop.configure(state='normal')
            return

        try:
            self.proc = subprocess.Popen([sys.executable, LAUNCHER], cwd=ROOT,
                                         creationflags=NO_WINDOW,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            messagebox.showerror('启动失败', repr(e))
            return

        self.btn_start.configure(state='disabled')
        self.status.set('正在启动…')
        self.root.update_idletasks()
        for _ in range(40):
            if server_up():
                self.status.set('已启动 · %s · %s%s' % (
                    REALM_LABEL[self.current_realm()], URL,
                    ' · 含 8766 代理' if self.current_realm() == 'cn' else ''))
                self.btn_stop.configure(state='normal')
                return
            if self.proc.poll() is not None:
                self.status.set('启动失败，进程已退出')
                self.btn_start.configure(state='normal')
                messagebox.showerror('启动失败', '服务进程退出，请检查 tools\\launcher\\aperadar.py 是否完整。')
                return
            time.sleep(0.25)
        self.status.set('启动超时，端口 %d 可能被占用' % PORT)
        self.btn_start.configure(state='normal')

    def stop(self):
        for p in (self.proc, self.proxy):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except Exception:
                    p.kill()
        self.proc = None
        self.proxy = None
        self.btn_start.configure(state='normal')
        self.btn_stop.configure(state='disabled')
        self.status.set('已停止')

    def on_close(self):
        for p in (self.proc, self.proxy):
            if p and p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=3)
                except Exception:
                    try:
                        p.kill()
                    except Exception:
                        pass
        self.root.destroy()


def selftest():
    root = tk.Tk()
    app = App(root)
    root.update_idletasks()
    root.update()
    print('selftest ok; realm=%s label=%s' % (app.current_realm(), app.realm_var.get()))
    for p in [r'I:\Games\World_of_Warships_CN360', r'E:\Games\World_of_Warships_ASIA',
              r'D:\Games\World_of_Warships_EU', r'C:\Games\World_of_Warships']:
        print('  %-42s -> %s' % (p, realm_from_path(p)))
    root.destroy()


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    else:
        r = tk.Tk()
        App(r)
        r.mainloop()
