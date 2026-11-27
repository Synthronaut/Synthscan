"""Original HUD painting restored from the pre-change project backup.

Field order, fonts, palette, pills, and chamfered outline retain the original
design. Optional compact mode reduces spacing and fits the window to its text.
Data and health remain owned by the current controller; this
module neither acquires metrics nor substitutes estimates for missing readings.
"""
from telemetry_labels import translate_region
from hud_layout import shard_display_name
import time


def render_original_bar(self):
    if not self.bar_canvas:
        return

    s = dict(self.state)
    for key in ("shard_pop", "srv_pop", "entities", "restarts"):
        if s.get(key) is not None:
            s[key] = int(s[key])
    game_running = s.get("connection_status") != "game_closed"
    shard_id = s.get("shard_id", "--") if game_running else "--"
    is_connected = bool(s.get("session_token") or s.get('last_known_identity'))
    sfps = s.get("server_fps") if is_connected else None
    cfps = s.get("client_fps")
    ping = s.get("ping_ms") if is_connected else None
    packet_ping = (s.get("metric_meta", {}).get("ping_ms") or {}).get("source") == "game_udp_ping_pong"
    rst = s.get("restarts") if is_connected else None
    shard_pop = s.get("shard_pop") if is_connected else None
    srv_pop = s.get("srv_pop") if is_connected else None
    ent = s.get("entities") if is_connected else None
    srv_id = s.get("srv_id", "--")
    srv_name = s.get("server_name", "--")
    callsign = s.get("callsign", "AWAITING TELEMETRY") if is_connected else "MAIN MENU"
    reg_raw = s.get("region_raw", "")
    loc_display = s.get("location_display", "--") if is_connected else "MAIN MENU"

    mem_rec = getattr(self, "memory_recovery", None) or getattr(self, "memory_hud", None)
    mem_state = mem_rec.cache_state() if mem_rec else None
    hide_alerts = bool(getattr(self, "hide_hud_alerts", False))
    notices_list = [] if hide_alerts else (getattr(self, "notifications_history", None) or [])
    nh_obj = None if hide_alerts else getattr(self, "notification_history", None)
    unread_notices = nh_obj.unread_count(notices_list) if hasattr(nh_obj, "unread_count") else len(notices_list)
    latest_notice_id = notices_list[-1].get("id") if notices_list and isinstance(notices_list[-1], dict) else None
    banner = {} if hide_alerts else (getattr(self, "banner_state", None) or {})
    banner_phase = banner.get("phase", "idle")
    banner_event = banner.get("event") if isinstance(banner.get("event"), dict) else None

    cfps_key = int(round(cfps)) if cfps is not None else None
    ping_key = (round(ping, 1) if packet_ping else int(round(ping))) if ping is not None else None
    sfps_key = round(sfps, 1) if sfps is not None else None

    cache_key = (
        game_running, is_connected, sfps_key, cfps_key, ping_key, packet_ping, rst, ent,
        shard_pop, srv_pop, shard_id, srv_id, srv_name, callsign,
        reg_raw, loc_display, self.bar_width,
        s.get("hop_status"), s.get("region_shards_seen"), s.get("health", {}).get("label"),
        (s.get('shard_observation') or {}).get('history_label'), s.get('feed_status'),
        hasattr(self, 'region_history'), hasattr(self, 'notification_history') and not hide_alerts,
        hide_alerts,
        len(notices_list), unread_notices, latest_notice_id,
        banner_phase, banner.get("stats_dy_frac", 0.0), banner.get("notif_dy_frac", -1.0),
        banner.get("hold_rem_frac", 0.0), (banner_event or {}).get("id"), banner.get("extra_count", 0),
        bool(getattr(self, 'activity_button', None)),
        mem_state,
    )
    if getattr(self, "_last_rendered_key", None) == cache_key:
        return
    self._last_rendered_key = cache_key

    c = self.bar_canvas
    c.delete("all")
    w, h = self.bar_width, self.BAR_HEIGHT

    # 1. Sleek Aerospace Chamfered Ribbon (flush at top y=0, straight right seam when HUD+ is docked)
    chamfer = 5
    has_docked_button = bool(getattr(self, "activity_button", None))
    right_chamfer = 0 if has_docked_button else chamfer
    points = [
        0, 0,
        w - 1, 0,
        w - 1, h - 1 - right_chamfer,
        w - 1 - right_chamfer, h - 1,
        chamfer, h - 1,
        0, h - 1 - chamfer,
    ]
    c.create_polygon(points, fill="#070a0f", outline="#1e293b", width=1)
    # Subtle slate bottom bezel line & aerospace tick marks
    c.create_line(chamfer, h - 1, w - 1 - right_chamfer, h - 1, fill="#1e293b", width=1)
    c.create_line(14, h - 1, 42, h - 1, fill="#334155", width=1)
    if w > 120:
        c.create_line(w - 42, h - 1, w - 14, h - 1, fill="#334155", width=1)
    def _canvas_ids():
        if not hasattr(c, "find_all"):
            return set()
        found = c.find_all()
        return set(found) if isinstance(found, (tuple, list, set)) else set()

    bg_ids = _canvas_ids()

    # Color-coded critical telemetry
    if sfps is not None:
        sfps_txt = f"SRV FPS: {sfps:.1f}"
        if sfps <= 5.0:
            sfps_col = "#ff2e55"
            sfps_bg = "#26080e"
            sfps_bdr = "#dc2626"
        elif sfps >= 25.0:
            sfps_col = "#22c55e"
            sfps_bg = "#042312"
            sfps_bdr = "#16a34a"
        else:
            sfps_col = "#62ccff"
            sfps_bg = "#261805"
            sfps_bdr = "#d97706"

    cfps = s.get("client_fps")

    srv_id = s.get("srv_id", "--")
    srv_name = s.get("server_name", "--")
    hop_status = s.get("hop_status", "")
    reg_seen = s.get("region_shards_seen", 0)

    ping = s.get("ping_ms") if is_connected else None
    if ping is None:
        ping_txt = "-- ms"
        ping_col = "#64748b"
    else:
        ping_txt = f"{ping:.1f}ms" if packet_ping else f"{ping:.0f}ms"
        if ping < 100:
            ping_col = "#22c55e"
        elif ping < 200:
            ping_col = "#62ccff"
        else:
            ping_col = "#ff2e55"

    rst = s.get("restarts") if is_connected else None
    if rst is None:
        rst_txt = "--"
        rst_col = "#64748b"
    else:
        rst_txt = str(rst)
        rst_col = "#22c55e" if rst == 0 else ("#62ccff" if rst <= 2 else "#ff2e55")

    # Live Server Population & Shard Population
    shard_pop = s.get("shard_pop") if is_connected else None
    srv_pop = s.get("srv_pop") if is_connected else None
    if is_connected and (shard_pop is not None or srv_pop is not None):
        if shard_pop is not None and srv_pop is not None:
            pop_txt = f"{shard_pop} (SRV: {srv_pop})"
        elif shard_pop is not None:
            pop_txt = f"{shard_pop}"
        else:
            pop_txt = f"SRV: {srv_pop}"

        if shard_pop is not None:
            if shard_pop < 85:
                pop_col = "#38bdf8"
            elif shard_pop < 98:
                pop_col = "#62ccff"
            else:
                pop_col = "#ef4444"
        else:
            pop_col = "#38bdf8"
    else:
        pop_txt = "--"
        pop_col = "#64748b"

    # Values have already passed the controller's session and freshness checks.
    # Never revive an expired value directly from the log reader here.
    ent_txt = f"{ent:,}" if ent is not None else "--"

    # Display server callsign, last shard, and region
    if is_connected:
        callsign = s.get("callsign", "AWAITING TELEMETRY")
        shard_str = f"SHARD {shard_id}"
        if srv_name != "--":
            shard_str += f" [{srv_name}]"
        elif srv_id != "--":
            shard_str += f" [SRV {srv_id}]"
        reg_txt = s.get("region_display", "--")
        reg_lbl_str = "REG:"
        reg_code = (s.get("region_raw") or "").lower()
        loc_txt = s.get("location_display", "--")
    else:
        callsign = "MAIN MENU"
        last_info = self.shard_tracker.get_last_visited()
        if last_info:
            last_cs = last_info.get("name") or last_info.get("callsign") or f"SHARD {last_info.get('shard_id', '--')}"
            last_reg = last_info.get("region_raw") or last_info.get("region", "")
            shard_str = f"LAST: {last_cs}"
            reg_txt = translate_region(last_reg)
            reg_lbl_str = "LAST REG:"
            reg_code = (last_reg or "").lower()
        else:
            shard_str = "STANDBY"
            reg_txt = "--"
            reg_lbl_str = "LAST REG:"
            reg_code = ""
        loc_txt = "MAIN MENU"

    pad_x = 12
    sep_gap = 10 if self.compact else 12
    lbl_gap = 5
    x = pad_x
    cy = h // 2
    font_std = ("Consolas", 8, "bold")
    has_segment = False

    def _begin_segment():
        nonlocal x, has_segment
        if has_segment:
            x += sep_gap
            c.create_line(x, 5, x, h - 6, fill="#1e293b", width=1)
            x += sep_gap
        has_segment = True

    # Dedicated real-time memory gauge & protected session recovery pill
    if mem_rec:
        mem_info = mem_rec.get_memory_info()
        status_text = mem_rec.status_text
        confirm_rem = max(0, int(mem_rec.confirm_until - time.time())) if mem_rec.confirm_until > time.time() else 0

        if status_text:
            badge_txt = status_text
            badge_col = "#62ccff"
            badge_bg = "#0c2134"
            badge_bdr = "#0284c7"
            has_meter = False
        elif confirm_rem > 0:
            badge_txt = f"CONFIRM RESTART? ({confirm_rem}s)"
            badge_col = "#f59e0b"
            badge_bg = "#261805"
            badge_bdr = "#d97706"
            has_meter = False
        elif mem_info:
            commit = mem_info["commit_gb"]
            if commit >= 36.0:
                badge_col = "#ff2e55"
                badge_bg = "#26080e"
                badge_bdr = "#dc2626"
                badge_txt = f"RAM: {commit:.0f}G [CRIT]"
            elif commit >= 28.0:
                badge_col = "#f59e0b"
                badge_bg = "#261805"
                badge_bdr = "#d97706"
                badge_txt = f"RAM: {commit:.0f}G [WARN]"
            else:
                badge_col = "#22c55e"
                badge_bg = "#042312"
                badge_bdr = "#16a34a"
                badge_txt = f"RAM: {commit:.0f}G"
            has_meter = True
        else:
            badge_col = "#64748b"
            badge_bg = "#070a0f"
            badge_bdr = "#1e293b"
            badge_txt = "RAM: --"
            has_meter = False

        _begin_segment()
        seg_start = x
        tmp_id = c.create_text(0, 0, text=badge_txt, font=font_std)
        tb = c.bbox(tmp_id)
        c.delete(tmp_id)
        text_w = (tb[2] - tb[0]) if tb else (len(badge_txt) * 7)
        gauge_space = 22 if has_meter else 10
        pill_w = max(112, gauge_space + text_w + 10)

        c.create_rectangle(x, 3, x + pill_w, h - 4, fill=badge_bg, outline=badge_bdr, width=1)

        if has_meter and mem_info:
            gx = x + 6
            gw = 12
            gh = 6
            gy = cy - 3
            fill_pct = min(1.0, max(0.05, commit / 32.0))
            fw = int(gw * fill_pct)
            c.create_rectangle(gx, gy, gx + gw, gy + gh, fill="#0f172a", outline="#334155", width=1)
            if fw > 0:
                c.create_rectangle(gx + 1, gy + 1, gx + fw, gy + gh - 1, fill=badge_col, outline="")

        c.create_text(x + gauge_space, cy, text=badge_txt, anchor="w", fill=badge_col, font=font_std)
        self.memory_hit = dict(left=seg_start, right=x + pill_w)
        x += pill_w

    # Keep stable server identity & region anchored BEFORE transient telemetry metrics
    # so popping metrics or changing digits never slide core labels horizontally.
    _begin_segment()
    lbl_id = c.create_text(x, cy, text="SERVER:", anchor="w", fill="#64748b", font=font_std)
    bbox = c.bbox(lbl_id)
    x = (bbox[2] + lbl_gap) if bbox else (x + 46)

    # Check if user set a custom nickname (e.g. "AEGIS", "PHANTOM BLADE")
    has_custom_callsign = bool(is_connected and shard_display_name(callsign))
    if has_custom_callsign:
        cs_id = c.create_text(x, cy, text=callsign, anchor="w", fill="#cbd5e1", font=font_std)
        bbox = c.bbox(cs_id)
        x = bbox[2] if bbox else (x + 95)
        _begin_segment()
        sh_item = c.create_text(x, cy, text=shard_str, anchor="w", fill="#94a3b8", font=font_std)
        bbox = c.bbox(sh_item)
        x = bbox[2] if bbox else (x + 120)
    else:
        # Clean unified server string: "SHARD 200 [GAME-7]" or "SHARD 200" (no duplicate "SHARD 200" stutter!)
        display_srv = shard_str if is_connected else callsign
        cs_id = c.create_text(x, cy, text=display_srv, anchor="w", fill="#cbd5e1", font=font_std)
        bbox = c.bbox(cs_id)
        x = bbox[2] if bbox else (x + 95)

    # Segment D: Region (Color-Coded: Asia=Dark Red, US=Blue, Europe=Gray, Australia=Yellow)
    reg_txt_low = reg_txt.lower()
    if "apse2" in reg_code or "aus" in reg_txt_low or "syd" in reg_txt_low:
        reg_col = "#eab308"  # Australia -> Yellow
    elif any(k in reg_code for k in ("ape", "apne", "apse", "asia")) or "asia" in reg_txt_low or "apac" in reg_txt_low:
        reg_col = "#dc2626"  # Asia -> Dark Red
    elif any(k in reg_code for k in ("use", "usw", "usc", "us")) or "us (" in reg_txt_low or "us-" in reg_txt_low or "usa" in reg_txt_low:
        reg_col = "#38bdf8"  # USA -> Blue
    elif any(k in reg_code for k in ("euw", "euc", "eu")) or "eu (" in reg_txt_low or "eu-" in reg_txt_low or "europe" in reg_txt_low:
        reg_col = "#94a3b8"  # Europe -> Gray
    else:
        reg_col = "#cbd5e1"

    _begin_segment()
    r_lbl = c.create_text(x, cy, text=reg_lbl_str, anchor="w", fill="#64748b", font=font_std)
    bbox = c.bbox(r_lbl)
    x = (bbox[2] + lbl_gap) if bbox else (x + 28)
    # Keep the original colored region label on the ribbon itself. Only the
    # chevron needs a separate interactive window when the ribbon is locked.
    r_val = c.create_text(x, cy, text=reg_txt, anchor="w", fill=reg_col, font=font_std)
    bbox = c.bbox(r_val)
    x = bbox[2] if bbox else (x + 90)
    if hasattr(self, 'region_history'):
        arrow_left = x + 2
        arrow = c.create_text(x + 5, cy, text='▾', anchor='w', fill=reg_col, font=font_std)
        bbox = c.bbox(arrow)
        x = bbox[2] if bbox else (x + 14)
        self.region_hit = dict(left=arrow_left, right=x + 4, value_x=3, label='', text='▾', color=reg_col,
                               region_text=reg_txt)

    if is_connected and shard_id != "--" and hop_status:
        is_new = "NEW" in hop_status
        h_col = "#38bdf8" if is_new else "#94a3b8"
        badge_txt = f"{hop_status} · {reg_seen} SEEN" if reg_seen > 0 else hop_status
        history_label = (s.get('shard_observation') or {}).get('history_label')
        if history_label:
            badge_txt += ' · ' + history_label
        _begin_segment()
        visit_item = c.create_text(x, cy, text=badge_txt, anchor="w", fill=h_col, font=font_std)
        tb = c.bbox(visit_item)
        x = tb[2] if tb else (x + len(badge_txt) * 6)

    # Show a badge only for an observed symptom, not a permanent health box.
    hlth = s.get("health") or {}
    if hlth.get("status") in ("DISCONNECTED", "RECOVERING", "STALLED", "SLOW", "PACKET_LOSS", "LATENCY"):
        _begin_segment()
        h_label = hlth["label"]
        tmp_h = c.create_text(0, 0, text=h_label, font=font_std)
        hb = c.bbox(tmp_h)
        c.delete(tmp_h)
        h_w = ((hb[2] - hb[0]) + 14) if hb else (len(h_label) * 6 + 14)
        c.create_rectangle(x, 3, x + h_w, h - 4, fill=hlth["bg_color"], outline=hlth["border_color"], width=1)
        c.create_text(x + h_w // 2, cy, text=h_label, anchor="center", fill=hlth["color"], font=font_std)
        x += h_w

    if s.get('feed_status'):
        _begin_segment()
        label = c.create_text(x, cy, text=s['feed_status'], anchor='w', fill='#62ccff', font=font_std)
        bounds = c.bbox(label)
        x = bounds[2] if bounds else x + 170

    # Missing telemetry occupies no space and never becomes a green health claim.
    if sfps is not None:
        _begin_segment()
        sfps_tid = c.create_text(x + 18, cy, text=sfps_txt, anchor="w", fill=sfps_col, font=font_std)
        tb = c.bbox(sfps_tid)
        sfps_w = (tb[2] - tb[0]) if tb else 80
        pill_w = max(106, 18 + sfps_w + 8)
        c.create_rectangle(x, 3, x + pill_w, h - 4, fill=sfps_bg, outline=sfps_bdr, width=1)
        c.tag_raise(sfps_tid)
        c.create_oval(x + 6, cy - 3, x + 12, cy + 3, fill=sfps_col, outline="")
        x += pill_w

    # Local frame presentation has an independent source and needs no server FPS.
    if cfps is not None:
        _begin_segment()
        label = c.create_text(x, cy, text="PLAYER FPS:", anchor="w", fill="#64748b", font=font_std)
        bounds = c.bbox(label)
        x = (bounds[2] + lbl_gap) if bounds else x + 72
        val_x = x
        value = c.create_text(val_x, cy, text=f"{cfps:.0f}", anchor="w", fill="#cbd5e1", font=font_std)
        bounds = c.bbox(value)
        x = max(val_x + 32, bounds[2]) if bounds else val_x + 32

    # Segment POP: Population (Shard Population & Local Node Server Population)
    if is_connected and pop_txt != "--":
        _begin_segment()
        pop_lbl = c.create_text(x, cy, text="POP:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(pop_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 28)
        val_x = x
        pop_val = c.create_text(val_x, cy, text=pop_txt, anchor="w", fill=pop_col, font=font_std)
        bbox = c.bbox(pop_val)
        x = max(val_x + 88, bbox[2]) if bbox else (val_x + 88)

    # Segment E: Only a fresh measured ping, never a placeholder.
    if ping is not None:
        _begin_segment()
        p_lbl = c.create_text(x, cy, text="NET RTT:" if packet_ping else "PING:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(p_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 32)
        val_x = x
        p_val = c.create_text(val_x, cy, text=ping_txt, anchor="w", fill=ping_col, font=font_std)
        bbox = c.bbox(p_val)
        x = max(val_x + 56, bbox[2]) if bbox else (val_x + 56)

    # Segment F: Restarts (Color Coded)
    if is_connected and rst_txt != "--":
        _begin_segment()
        rst_lbl = c.create_text(x, cy, text="RST:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(rst_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 28)
        val_x = x
        rst_val = c.create_text(val_x, cy, text=rst_txt, anchor="w", fill=rst_col, font=font_std)
        bbox = c.bbox(rst_val)
        x = max(val_x + 22, bbox[2]) if bbox else (val_x + 22)

    # Segment G: Fresh entities only, with no fallback to old log values.
    if ent is not None:
        _begin_segment()
        e_lbl = c.create_text(x, cy, text="ENT:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(e_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 28)
        val_x = x
        e_val = c.create_text(val_x, cy, text=ent_txt, anchor="w", fill="#cbd5e1", font=font_std)
        bbox = c.bbox(e_val)
        x = max(val_x + 60, bbox[2]) if bbox else (val_x + 60)

    # Logs provide a last-known location hint, not continuous player tracking.
    if is_connected and loc_txt not in ("--", "UNKNOWN", ""):
        loc_short = loc_txt if len(loc_txt) <= 26 else (loc_txt[:25] + "…")
        _begin_segment()
        l_lbl = c.create_text(x, cy, text="LAST LOC:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(l_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 58)
        l_val = c.create_text(x, cy, text=loc_short, anchor="w", fill="#38bdf8", font=font_std)
        bbox = c.bbox(l_val)
        x = bbox[2] if bbox else (x + 65)

    stats_ids = _canvas_ids() - bg_ids

    # Segment H: Historic Notifications Drop-Down Trigger (ALERTS: N ▾)
    if hasattr(self, "notification_history") and not hide_alerts:
        from companion_toasts import event_style
        latest_ev = banner_event or (notices_list[-1] if notices_list and isinstance(notices_list[-1], dict) else None)
        alert_col = (event_style(latest_ev)["accent"] if latest_ev else "#38bdf8") if unread_notices > 0 else "#64748b"
        if banner_phase != "idle" and banner_event:
            target_right_x = max(x, min(max(w - 130, x), 740))
            x = target_right_x
        _begin_segment()
        seg_left = x
        a_lbl = c.create_text(x, cy, text="ALERTS:", anchor="w", fill="#64748b", font=font_std)
        bbox = c.bbox(a_lbl)
        x = (bbox[2] + lbl_gap) if bbox else (x + 44)
        a_txt = f"{unread_notices} ▾"
        val_x = x
        a_val = c.create_text(val_x, cy, text=a_txt, anchor="w", fill=alert_col, font=font_std)
        bbox = c.bbox(a_val)
        x = max(val_x + 30, bbox[2]) if bbox else (val_x + 30)
        self.notices_hit = dict(
            left=seg_left - 2,
            right=x + 4,
            value_x=3,
            label="ALERTS:",
            text=a_txt,
            color=alert_col,
            count=unread_notices,
        )
    else:
        self.notices_hit = None

    base_content_width = x + pad_x

    # In-Bar 10-Second Scroll-Down Notification Animation
    if banner_phase != "idle" and banner_event and not hide_alerts:
        from companion_toasts import event_style
        st = event_style(banner_event)
        stats_dy = int(round(h * float(banner.get("stats_dy_frac", 0.0))))
        notif_dy = int(round(h * float(banner.get("notif_dy_frac", 0.0))))
        hold_rem = max(0.0, min(1.0, float(banner.get("hold_rem_frac", 0.0))))
        extra_cnt = int(banner.get("extra_count", 0) or 0)

        # Hide stats items as soon as the alert banner slides in so letters never bleed through
        if abs(stats_dy) > 0:
            for iid in stats_ids:
                c.delete(iid)

        banner_right = (self.notices_hit["left"] - sep_gap - 4) if (hasattr(self, "notification_history") and getattr(self, "notices_hit", None)) else (w - pad_x)
        banner_right = max(240, min(w - 8, banner_right))
        ny1 = max(2, notif_dy + 2)
        ny2 = max(ny1 + 8, notif_dy + h - 3)
        ncy = (ny1 + ny2) // 2

        c.create_rectangle(pad_x - 4, ny1, banner_right, ny2, fill=st["bg"], outline=st["border"], width=1)

        pill_txt = st["label"]
        tmp_p = c.create_text(0, 0, text=pill_txt, font=font_std)
        pb = c.bbox(tmp_p)
        c.delete(tmp_p)
        pill_w = ((pb[2] - pb[0]) + 14) if pb else (len(pill_txt) * 7 + 14)
        px1 = pad_x + 2
        px2 = px1 + pill_w
        c.create_rectangle(px1, ny1 + 2, px2, ny2 - 2, fill=st["pill_bg"], outline=st["accent"], width=1)
        c.create_text((px1 + px2) // 2, ncy, text=pill_txt, anchor="center", fill=st["pill_fg"], font=font_std)

        tx = px2 + 10
        title_str = str(banner_event.get("title") or "Notification").strip()
        if extra_cnt > 0:
            title_str += f" (+{extra_cnt} more)"
        max_title_chars = max(12, int((banner_right - tx - 14) / 7.2))
        if len(title_str) > max_title_chars:
            title_str = title_str[: max(1, max_title_chars - 1)] + "…"
        t_item = c.create_text(tx, ncy, text=title_str, anchor="w", fill="#f8fafc", font=font_std)
        tb = c.bbox(t_item)
        tx = (tb[2] + 8) if tb else (tx + len(title_str) * 7 + 8)

        detail_str = str(banner_event.get("detail") or "").strip()
        if detail_str and tx < banner_right - 90:
            max_chars = max(12, int((banner_right - tx - 14) / 6.5))
            if len(detail_str) > max_chars:
                detail_str = detail_str[: max(1, max_chars - 1)] + "…"
            d_item = c.create_text(tx, ncy, text="·  " + detail_str, anchor="w", fill=st["accent"], font=font_std)
            db = c.bbox(d_item)
            tx = db[2] if db else (tx + len(detail_str) * 7)

        if hold_rem > 0:
            prog_w = max(4, int((banner_right - (pad_x - 4)) * hold_rem))
            c.create_line(pad_x - 4, ny2, (pad_x - 4) + prog_w, ny2, fill=st["accent"], width=2)

        notices_w = (w - banner_right) if hasattr(self, "notification_history") else pad_x
        base_content_width = max(base_content_width, min(1180, max(760, tx + notices_w + 28)))

    # Saved medical text has no verified automatic source. It belongs in the
    # app's manual notes, never in this ribbon as the player's active imprint.
    self._content_width = base_content_width
