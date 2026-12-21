"""Drives the real window with a simulated agent. No D-Bus, no devices."""
import faulthandler,os; faulthandler.dump_traceback_later(int(os.environ.get("HANG","40")))
import sys,json,copy; import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from knurl import app as A, config as cfg
from knurl.app import *
OUT=sys.argv[1]
K=lambda *k:{"type":"keys","keys":list(k)}
conf=cfg.validate({**cfg.EMPTY,"devices":{"m":{"name":"MX Master 3S","kind":"mouse","settings":{"thumb_step":2}},"k":{"name":"MX Keys S","kind":"keyboard"}},
 "profiles":[{"id":"default","name":"All applications","match":[],"bindings":{"m":{"0x0053":K("KEY_COPY"),"0x0056":K("KEY_PASTE"),"thumb_up":K("KEY_LEFTMETA","KEY_EQUAL"),"thumb_down":K("KEY_LEFTMETA","KEY_MINUS"),
  "0x00c3":{"type":"gesture","gestures":{"tap":K("KEY_LEFTMETA"),"up":K("KEY_LEFTMETA","KEY_W"),"down":K("KEY_LEFTMETA","KEY_D"),"left":{"type":"preset","id":"desktop_next"},"right":{"type":"preset","id":"desktop_prev"}}}}}},
  {"id":"ff","name":"Firefox","match":["firefox"],"bindings":{"m":{"0x0053":{"type":"preset","id":"back"}}}}]})
C=lambda k,n,r:{"key":k,"name":n,"raw_xy":r}
from knurl.controls import CONTROLS
hosts=[{"name":"Laptop","paired":True,"current":True},{"name":"WORK-PC","paired":True,"current":False},{"name":"","paired":False,"current":False}]
mouse={"key":"m","online":True,"name":"MX Master 3S","kind":"mouse","firmware":"RBM 22.02","dpi_values":list(range(200,8001,50)),"thumb_wheel":True,
 "controls":[C(f"0x{c:04x}",CONTROLS[c],True) for c in (0x52,0x53,0x56,0xc3,0xc4)],
 "state":{"battery":{"percent":95,"charging":False},"dpi":1600,"ratchet":True,"smartshift":20,"wheel_invert":False,"smooth":False,"thumb_invert":False,"thumb_diverted":True,"hosts":hosts}}
kb={"key":"k","online":True,"name":"MX Keys S","kind":"keyboard","firmware":"RBK 81.02","backlight_levels":8,"lock_keys":["Caps Lock","Num Lock","Insert","Super"],"thumb_wheel":False,
 "controls":[{**C(f"0x{c:04x}",CONTROLS[c],False),"position":p} for p,c in enumerate((0,0xc7,0xc8,0xe2,0xe3,0x103,0x108,0x11c,0xe4,0xe5,0xe6,0xe7,0xe8,0xe9,0x0a,0x10a,0xea,0x6f)) if c for p in [p if p<=12 else 0]],
 "state":{"battery":{"percent":10,"charging":False},"backlight_mode":"auto","backlight_level":2,"fn_swap":True,"disabled_keys":[],"hosts":hosts}}
class Fake:
    def __init__(s): s.s={"devices":[mouse,kb],"config":conf,"app":"firefox","rival":None,"active":True,"profile":"default","errors":{}}; s.saves=0
    def state(s): return json.loads(json.dumps(s.s))
    def set_config(s,c,done):
        c=json.loads(json.dumps(c))
        def fin():
            s.saves+=1
            try: s.s["config"]=cfg.validate(c); done(None); s.changed()
            except Exception as e: done(str(e))
            return False
        GLib.timeout_add(30,fin)
    def on_changed(s,cb): s.changed=cb
    def call(s,*a,**k): return ()
A.Client=Fake
def shot(w,name):
    p=Gtk.WidgetPaintable.new(w); s=Gtk.Snapshot(); p.snapshot(s,w.get_width(),w.get_height())
    w.get_renderer().render_texture(s.to_node(),None).save_to_png(f'{OUT}/{name}.png')
def find(w,t,pred=lambda x:True):
    r=[w] if isinstance(w,t) and pred(w) else []; c=w.get_first_child()
    while c: r+=find(c,t,pred); c=c.get_next_sibling()
    return r
a=App(); fails=[]
def check(n,ok): print(('ok   ' if ok else 'FAIL ')+n,flush=True)
def script():
    w=a.get_active_window(); c=w.client; mgr=Adw.StyleManager.get_default()
    def go(sel,tab=None):
        if tab: w.tabs[sel]=tab
        w.selected=sel; w.show_page(keep_scroll=False)
    mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK); yield 700
    w.parts['device:m']='0x00c3'; go('device:m'); yield 700
    shot(w,'d-buttons')
    mgr.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT); yield 500
    shot(w,'l-buttons')
    # pick an action through the inspector, then undo
    insp=find(w,A.Inspector)[0]; page=w.content.get_child()
    lib=scrollers(insp)[0]; lib.get_vadjustment().set_value(300); yield 100
    insp._aim('up'); insp.library.on_choose({"type":"preset","id":"overview"}); yield 400
    b=lambda:c.s["config"]["profiles"][0]["bindings"]["m"]["0x00c3"]["gestures"]["up"]
    check('gesture saved',b()=={"type":"preset","id":"overview"})
    check('page not rebuilt on edit',w.content.get_child() is page); check('library scroll kept',lib.get_vadjustment().get_value()==300)
    w._toast.emit('button-clicked'); yield 400
    check('undo restores',b()==K("KEY_LEFTMETA","KEY_W"))
    go('device:m','settings'); yield 600
    shot(w,'l-settings'); w.set_default_size(1320,480); yield 700
    sc=[s for s in scrollers(w.content) if s.get_mapped() and s.get_vadjustment().get_upper()>s.get_height()+50][0]; adj=sc.get_vadjustment()
    adj.set_value(1e6); yield 200
    at=adj.get_value(); page=w.content.get_child()
    sw=[s for s in find(w.content,Adw.SwitchRow) if s.get_title()=='Reverse direction'][0]; sw.set_active(True); yield 500
    check(f'switch keeps scroll ({at:.0f})',at>50 and adj.get_value()==at and w.content.get_child() is page); check('switch saved',c.s["config"]["devices"]["m"]["settings"]["thumb_invert"] is True)
    sl=find(w.content,Gtk.Scale)[0]; n=c.saves
    for v in (1650,1700,1800): sl.set_value(v)
    yield 700
    check('slider keeps scroll, one save',adj.get_value()==at and c.saves==n+1 and c.s["config"]["devices"]["m"]["settings"]["dpi"]==1800)
    n=c.saves; mouse["state"]["battery"]["percent"]=94; c.changed(); yield 200
    check('battery news: no rebuild, no save',w.content.get_child() is page and c.saves==n)
    w.show_page(); yield 400
    ad=[s for s in scrollers(w.content) if s.get_mapped() and s.get_vadjustment().get_upper()>s.get_height()+50][0].get_vadjustment(); check('forced rebuild keeps scroll',abs(ad.get_value()-at)<2)
    w.set_default_size(1320,820)
    kbind=c.s['config']['profiles'][0]['bindings'].setdefault('k',{}); kbind['0x000a']={'type':'ring'}; c.changed(); yield 100
    go('device:k','bindings'); yield 600
    shot(w,'l-keys'); go('device:k','settings'); yield 500
    shot(w,'l-keyboard'); go('device:m','computers'); yield 500
    shot(w,'l-computers')
    go('sequences'); yield 300
    w._show_guide(); yield 600
    shot(w,'l-guide-sequences')
    check('guide opens',w.get_visible_dialog() is not None); w.get_visible_dialog().force_close(); yield 300
    go('device:m','settings'); yield 300; w._show_guide(); yield 600
    shot(w,'l-guide-pointer'); w.get_visible_dialog().force_close(); yield 300
    for sc in scrollers(w.content):
        adj=sc.get_vadjustment(); adj.set_value(adj.get_upper()-adj.get_page_size())
    yield 400
    shot(w,'l-thumb')
    go('device:m','device'); yield 500
    check('firmware row has a button',bool(getattr(w,'_fw_views',{}).get('m')))
    w._fw_views['m']({'state':'update','installed':'RBM22.02_B0009','latest':'RBM22.03_B0011','device_id':'x'}); yield 200
    shot(w,'l-firmware-update')
    w._fw_views['m']({'state':'current','installed':'RBM22.02_B0009','device_id':'x'}); yield 200
    shot(w,'l-firmware')
    go('ring'); yield 600
    shot(w,'l-ring'); mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK); yield 400
    shot(w,'d-ring'); go('sequences'); yield 400
    shot(w,'d-seq0'); w._new_sequence('Morning setup'); yield 200
    sid=w.config["sequences"][0]["id"]
    for s in ({"type":"launch","command":"firefox"},{"type":"wait","ms":500},{"type":"text","text":"Hello"}): w._add_step(sid,s); yield 150
    shot(w,'d-seq'); go('general'); yield 400
    shot(w,'d-general'); w.profile_id='ff'; go('device:m','bindings'); yield 500
    shot(w,'d-firefox'); w.split.set_show_content(True); w.set_default_size(700,700); yield 900
    shot(w,'d-narrow'); find(w,A.DeviceStage)[0].buttons['0x0053'].emit('clicked'); yield 700
    shot(w,'d-narrow-open'); w.set_default_size(440,700); yield 900
    sp=find(w,Adw.OverlaySplitView)[0]; shot(w,'d-phone-open'); sp.set_show_sidebar(False); yield 600
    print('min width got',w.get_width()); shot(w,'d-phone')
    # other models: the generic mouse drawing, the compact keyboard, and the plain list when nothing fits
    def dev(key,name,kind,ctl,**extra): return {"key":key,"online":True,"name":name,"kind":kind,"firmware":"","thumb_wheel":False,"controls":ctl,
        "state":{"battery":{"percent":70,"charging":False},"hosts":hosts},**extra}
    others=[dev("m4","MX Master 4","mouse",[C(f"0x{x:04x}",CONTROLS[x],True) for x in (0x52,0x53,0x56,0xc3,0xc4,0x1a0)],thumb_wheel=True,dpi_values=[400,800,1600]),
        dev("a3","MX Anywhere 3","mouse",[C(f"0x{x:04x}",CONTROLS[x],True) for x in (0x52,0x53,0x56,0xc4)]),
        dev("mini","MX Keys Mini","keyboard",[{**C(f"0x{x:04x}",CONTROLS.get(x,"Delete"),False),"position":i+1} for i,x in enumerate((0xd1,0xd2,0xd3,0xe2,0xe3,0x103,0x108,0x10a,0x11c,0xe5,0xe7,0xe8,0xe9,0x117))]),
        dev("k380","Bluetooth Multi-Device Keyboard K380","keyboard",[{**C(f"0x{x:04x}",CONTROLS[x],False),"position":p} for x,p in ((0xd5,4),(0xba,5),(0xd6,6),(0xbd,7),(0x06,8),(0xe5,9),(0x05,10),(0x03,11),(0xe8,12),(0xe9,0),(0xbe,0),(0xc2,0))])]
    w.set_default_size(1320,820); c.s["devices"]+=others; c.changed(); yield 900
    for d in others:
        go("device:"+d["key"],"bindings"); yield 700
        shot(w,"m-"+d["key"])
    c.s["devices"]=c.s["devices"][:2]; c.changed(); yield 300
    c.s["rival"]="Solaar"; mouse["online"]=False; w.set_default_size(1320,820); c.changed(); yield 700
    shot(w,'d-offline')
    # The service stops (for example Quit in the tray): the window starts it and comes back by itself.
    c.s["rival"]=None; mouse["online"]=True; real=c.state; down=[3]; c.started=0
    def flaky():
        if down[0]: down[0]-=1; raise GLib.Error("not running")
        return real()
    c.state=flaky; c.start_service=lambda done: (setattr(c,'started',c.started+1), done(None))
    w.reload(); yield 300
    shot(w,'d-starting')
    w._status_sync and find(w,Gtk.Switch)[0].set_active(not find(w,Gtk.Switch)[0].get_active()); yield 100
    yield 3500
    check('service started once',c.started==1)
    check('window back after service start',w.selected is not None and not isinstance(w.content.get_child(),Adw.StatusPage))
def start(*_):
    it=script()
    def step():
        try: GLib.timeout_add(next(it),step)
        except StopIteration: a.quit()
        except Exception:
            import traceback; traceback.print_exc(); a.quit()
        return False
    GLib.timeout_add(900,step)
a.connect('activate',start); a.run([])
