// Signal Type. All geometry is in 1080 x 1920 design coordinates.
// One seekable drawing pass. No animation state depends on the previous frame.
(() => {
  const canvas = document.getElementById("graphics"),
    ctx = canvas.getContext("2d"),
    camera = document.getElementById("camera"),
    C = window.signalCopy,
    W = C.words,
    gold = C.accent,
    sun = C.highlight,
    white = C.ink,
    scale = canvas.width / 1080,
    base = [0, 26, 68, 160, 257, 286, 380, 424, 518, 578, 689, 786, 867, 974];
  const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x)),
    out = (x) => 1 - (1 - clamp(x)) ** 3,
    rad = Math.PI / 180;
  let f, row, cx, cy, fw, fh, zoom, dx, dy;
  const rise = (start, length = 10) => out((f - start) / length);
  const linear = (start, length) => clamp((f - start) / length);
  function group(fn, x = 0, y = 0, angle = 0, size = 1, alpha = 1, blur = 0) {
    if (alpha <= 0 || size <= 0) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle * rad);
    ctx.scale(size, size);
    ctx.globalAlpha *= clamp(alpha);
    if (blur > 0.5) ctx.filter = "blur(" + blur * scale + "px)";
    fn();
    ctx.restore();
  }
  function glow(color, amount) {
    ctx.shadowColor = color;
    ctx.shadowBlur = scale * amount;
  }
  function label(
    s,
    x,
    y,
    width,
    height,
    color = white,
    font = "bold",
    angle = 0,
    outline = false,
  ) {
    if (!s || height <= 0 || width <= 0) return;
    group(
      () => {
        ctx.font =
          font === "tall"
            ? "100px Display"
            : (font === "lite" ? "400" : "700") + " 100px Body";
        ctx.letterSpacing = font === "tall" ? "-1px" : "-4px";
        ctx.textAlign = "center";
        ctx.textBaseline = "alphabetic";
        const m = ctx.measureText(s),
          a = m.actualBoundingBoxAscent,
          b = m.actualBoundingBoxDescent;
        ctx.scale(width / Math.max(1, m.width), height / Math.max(1, a + b));
        const top = (a - b) / 2;
        if (outline) {
          ctx.strokeStyle = white;
          ctx.lineWidth = 2;
          ctx.strokeText(s, 0, top);
        }
        ctx.fillStyle = color;
        ctx.fillText(s, 0, top);
      },
      x,
      y,
      angle,
    );
  }
  function giant(s, x, y, w, h, color = gold, p = 1) {
    if (!p) return;
    group(
      () => {
        glow("#160b04ad", 22);
        label(s, 0, 12, w, h, "#59280d", "tall");
        label(s, 0, 0, w, h, color, "tall", 0, true);
      },
      x,
      y + 130 * (1 - p),
      0,
      1,
      p,
      15 * (1 - p),
    );
  }
  function stack(lines, x, y, width, h, start, step, angle = 0) {
    lines.forEach((s, i) => {
      const p = rise(start + i * step, 9);
      if (!p) return;
      group(
        () => {
          glow("#110803ae", 30);
          label(s, 0, 0, Math.min(width, s.length * h * 0.78), h);
        },
        x,
        y + i * h * 0.96 + 180 * (1 - p),
        angle,
        1.35 - 0.35 * p,
        p,
        21 * (1 - p),
      );
    });
  }
  // Glyph centres follow arc length. Reverse curvature for the lower branch.
  function arc(words, x, y, radius, center, span, h, lower = false) {
    const glyphs = [...words.join(" ")],
      widths = glyphs.map((l) =>
        /[il !.,]/.test(l) ? 0.44 : /[wmMW]/.test(l) ? 1.45 : 1,
      );
    const unit = span / widths.reduce((a, b) => a + b, 0);
    let pos = center - span / 2;
    glyphs.forEach((ch, i) => {
      const degrees = unit * widths[i],
        angle = pos + degrees / 2,
        theta = angle * rad;
      pos += degrees;
      if (ch === " ") return;
      const top = lower ? 1 : -1;
      const reverse = lower || words[0] === W.orbit[0];
      const color =
        words.length === 1
          ? white
          : i < words[0].length
            ? reverse
              ? white
              : gold
            : reverse
              ? gold
              : white;
      label(
        ch,
        x + radius * Math.sin(theta),
        y + top * radius * Math.cos(theta),
        degrees * rad * radius * 0.94,
        h * (/[aceimnorsuvwxz]/.test(ch) ? 0.75 : 1),
        color,
        "bold",
        lower ? -angle : angle,
      );
    });
  }
  function halo(words, p) {
    let r = clamp(fw * 0.83, 208, 435);
    let y = Math.max(cy, r + 72);
    group(
      () => {
        glow("#20120bd9", 17);
        arc(words, 0, 0, r, -85 * (1 - p), 119, Math.min(65, r * 0.21));
      },
      clamp(cx, r, 1080 - r),
      y,
      0,
      1,
      p,
      10 * (1 - p),
    );
  }
  function path(d, color) {
    ctx.fillStyle = color;
    ctx.fill(new Path2D(d));
  }
  function cutout() {
    group(() => {
      ctx.translate(dx, dy);
      ctx.scale(zoom, zoom);
      ctx.globalCompositeOperation = "destination-out";
      ctx.fillStyle = "black";
      for (let points of row.paths || []) {
        ctx.beginPath();
        points.forEach(([x, y]) => ctx.lineTo(x, y));
        ctx.closePath();
        ctx.fill();
      }
    });
  }
  function badge(x, y, amount, s) {
    group(
      () => {
        glow("#ff9700bc", 70);
        ctx.beginPath();
        for (let i = 0; i < 10; i++) {
          const a = (i * Math.PI) / 5 - Math.PI / 2,
            start = i % 2 ? 200 : 248,
            r = start + amount * ((i % 2 ? 119 : 213) - start);
          ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
        }
        if (amount < 0.01) {
          ctx.beginPath();
          ctx.rect(-173, -173, 346, 346);
        }
        ctx.closePath();
        ctx.fillStyle = gold;
        ctx.fill();
        glow("#8e430c80", 15);
        label(s, 0, 0, 230, 119, white, "tall");
      },
      x,
      y,
      -5 + 17 * amount,
      rise(106, 9),
    );
  }
  function faceCrop(sx, sy, sw, sh, x, y, w, h) {
    if (row.tile === undefined) return;
    const i = row.tile,
      img = document.getElementById("sheet" + Math.floor(i / 100));
    if (img.naturalWidth)
      ctx.drawImage(
        img,
        192 * ((i % 10) + sx),
        240 * ((Math.floor(i / 10) % 10) + sy),
        192 * sw,
        240 * sh,
        x,
        y,
        w,
        h,
      );
  }
  function fragments(p) {
    // The eyes and mouth are separate, displaced magnifications of the current frame.
    [
      [0.02, 0.23, 0.47, 0.34, -0.75, -0.22, 0.65, 0.44],
      [0.49, 0, 0.48, 0.57, 0.06, -0.68, 0.55, 0.78],
      [0.16, 0.61, 0.7, 0.31, -0.38, 0.26, 0.91, 0.41],
    ].forEach(([u, v, a, b, x, y, w, h], i) => {
      if (row.tile === undefined) return;
      group(
        () => {
          ctx.beginPath();
          ctx.roundRect(0, 0, fw * w, fh * h, [
            1,
            i === 1 ? fw * 0.25 : 1,
            0,
            0,
          ]);
          glow("#1c0f08c0", 28);
          ctx.fillStyle = "white";
          ctx.fill();
          ctx.clip();
          faceCrop(u, v, a, b, 0, 0, fw * w, fh * h);
          ctx.strokeStyle = "#ffffffaa";
          ctx.lineWidth = 7;
          ctx.stroke();
        },
        cx + x * fw + (1 - p) * (i - 1) * 155,
        cy + y * fh,
        0,
        1,
        p,
      );
    });
  }
  function strip(y, h, x) {
    group(
      () => {
        ctx.beginPath();
        for (let k = 0; k <= 35; k++)
          ctx.lineTo(k * 35, 5 * Math.sin(k * 0.5) + 2 * Math.sin(k * 1.7));
        for (let k = 35; k >= 0; k--)
          ctx.lineTo(k * 35, h + 6 * Math.sin(k * 0.7));
        ctx.closePath();
        ctx.clip();
        ctx.fillStyle = "#d4fafa";
        ctx.fillRect(0, -10, 1280, h + 20);
        ctx.filter = "invert(1) hue-rotate(8deg)";
        faceCrop(0, 0.2, 1, 0.5, 360, -40, 380, h + 80);
      },
      x - 65,
      y,
    );
  }
  function beam(s) {
    const q = rise(380, 18);
    group(
      () => {
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(1480, -450);
        ctx.lineTo(1480, 20);
        ctx.closePath();
        ctx.fillStyle = gold;
        ctx.fill();
        ctx.clip();
        for (let r = 0; r < 6; r++)
          for (let i = 0; i < 15; i++) {
            ctx.beginPath();
            ctx.arc(
              i * 112 + (r % 2) * 55 - (((f - 380) * 5) % 112),
              -32 - r * 94,
              51,
              0,
              7,
            );
            glow("#9e4d1490", 20);
            ctx.fillStyle = (i + 2 * r) % 3 ? white : sun;
            ctx.fill();
          }
      },
      335 - 405 * linear(380, 44),
      590 + 470 * linear(380, 44),
      -14,
      q,
    );
    group(
      () => {
        label(s, 570, -192, 813, 60, white, "lite", -16.8);
      },
      335 - 405 * linear(380, 44),
      590 + 470 * linear(380, 44),
      -14,
      1,
      rise(389, 17),
    );
  }
  function artwork(id, x, y, w, h) {
    const img = document.getElementById(id);
    if (!img || !img.naturalWidth) return false;
    const k = Math.min(w / img.naturalWidth, h / img.naturalHeight);
    ctx.drawImage(
      img,
      x - (img.naturalWidth * k) / 2,
      y - (img.naturalHeight * k) / 2,
      img.naturalWidth * k,
      img.naturalHeight * k,
    );
    return true;
  }
  function cards() {
    const steps = [598, 620, 657, 638],
      entry = rise(578, 9);
    const y = 440;
    W.cards.forEach((s, i) => {
      const q = rise(steps[i], 7),
        pulse = q * (1 - q) * 0.34;
      group(
        () => {
          glow("#33160499", 26);
          let g = ctx.createLinearGradient(-190, 200, 200, -190);
          g.addColorStop(0, gold);
          g.addColorStop(0.4, "#ffc15b");
          g.addColorStop(1, gold);
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.roundRect(-192, -192, 384, 384, 32);
          ctx.fill();
          ctx.strokeStyle = "#ffde9e";
          ctx.lineWidth = 4;
          ctx.stroke();
          glow("#ffffff50", 10);
          if (!artwork("logo" + i, 0, 0, 312, 240)) {
            if (i === 1 || i === 3) {
              ctx.beginPath();
              ctx.arc(0, 0, 107, 0, 7);
              ctx.lineWidth = 5;
              ctx.strokeStyle = white;
              ctx.stroke();
            }
            label(
              s,
              0,
              0,
              305,
              i % 2 ? 53 : 45,
              white,
              i % 2 ? "bold" : "lite",
            );
          }
        },
        335 + 410 * (i % 2),
        y + (i < 2 ? -204 : 204),
        0,
        0.91 + 0.09 * entry + pulse,
        entry,
        13 * (1 - q),
      );
    });
    cutout();
    const points = [
      [578, -60, y],
      [600, 382, y - 140],
      [623, 817, y - 140],
      [642, 858, y + 290],
      [662, 250, y + 245],
      [686, 411, y + 189],
    ];
    const j = points.findIndex((a) => a[0] > f);
    if (j > 0) {
      const [n, x, y0] = points[j - 1],
        [m, x2, y2] = points[j],
        v = rise(n, m - n - 5);
      group(
        () => {
          const d = new Path2D(
            "M0 0 L9 71 L25 54 L40 81 L53 74 L37 46 L60 43Z",
          );
          ctx.strokeStyle = "black";
          ctx.lineWidth = 6;
          ctx.stroke(d);
          ctx.fillStyle = white;
          ctx.fill(d);
        },
        x + (x2 - x) * v,
        y0 + (y2 - y0) * v,
        -8,
        0.72,
      );
    }
  }
  function social(x, y, width, p) {
    group(
      () => {
        ctx.lineWidth = 6;
        ctx.strokeStyle = f > 884 && f < 941 ? "#f34abc" : white;
        ctx.beginPath();
        ctx.roundRect(-44, -44, 88, 88, 22);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(0, 0, 21, 0, 7);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(26, -26, 3, 0, 7);
        ctx.stroke();
        label(C.handle, 0, 98, 330, 36, white);
      },
      x,
      y,
      0,
      width / 330,
      p,
    );
  }
  function outro() {
    ctx.fillStyle = "#060405";
    ctx.fillRect(0, 0, 1080, 1920);
    const q = rise(786, 32),
      fade = rise(862, 13),
      spark = 1 - Math.abs(2 * linear(786, 32) - 1);
    group(
      () => {
        let g = ctx.createLinearGradient(-350, 0, 350, 0);
        g.addColorStop(0, gold);
        g.addColorStop(1, "#fa5137");
        glow("#ff6734", 48 + spark * 90);
        if (!artwork("mark", 0, 0, 768, 342)) {
          label(C.brand, 0, -38, 672, 201, g, "bold", -9);
          label(C.suffix, 147, 123, 424, 54, white, "bold");
        }
        ctx.globalCompositeOperation = "lighter";
        const x = -720 + 1450 * linear(788, 29);
        ctx.globalAlpha *= spark * 0.65;
        let glowBand = ctx.createRadialGradient(x, -32, 0, x, -32, 300);
        glowBand.addColorStop(0, "#fffefaee");
        glowBand.addColorStop(1, "#fffefa00");
        ctx.fillStyle = glowBand;
        ctx.fillRect(-900, -380, 1800, 760);
      },
      540,
      827,
      -8 * (1 - q),
      1 + 1.7 * (1 - q),
      (0.18 + 0.82 * q) * (1 - 0.86 * fade),
    );
    W.motto.forEach((s, i) => {
      const widths = [96, 184, 189, 314],
        xs = [441, 591, 367, 634];
      group(
        () =>
          label(
            s,
            xs[i],
            1067 + 80 * (i >> 1),
            widths[i],
            45,
            i % 2 ? gold : white,
            "lite",
          ),
        0,
        0,
        0,
        1,
        rise(815 + i * 6, 6) * (1 - 0.86 * fade),
      );
    });
    social(540, 924, 405, fade);
  }
  function direct() {
    let angle = 0,
      blur = 0,
      pan = 0,
      tilt = 0;
    zoom = 1.02;
    if (f < 26) {
      zoom = 1.46 - 0.27 * rise(1, 10);
      angle = 7 * rise(0, 7) * (1 - rise(20, 6));
      blur = 11 * rise(0, 8);
    } else if (f < 68) {
      zoom = 1.29 - 0.28 * linear(26, 42);
    } else if (f < 160) {
      zoom = 1.45 - 0.44 * rise(90, 35) + 0.19 * rise(137, 20);
      pan = 106 * rise(84, 22) - 186 * rise(133, 23);
    } else if (f < 257) {
      zoom = 1.24 - 0.24 * rise(190, 47);
    } else if (f < 286) {
      zoom = 1.22 + 0.17 * linear(257, 29);
    } else if (f < 424) {
      zoom = 1.5 - 0.46 * rise(324, 33) + 0.48 * rise(380, 37);
      tilt = 530 * rise(380, 40);
      pan = -247 * rise(380, 39);
    } else if (f < 518) {
      zoom = 1.33 - 0.32 * rise(439, 30) + 0.15 * rise(485, 25);
      tilt = -130 * rise(480, 27);
    } else if (f < 578) {
      zoom = 1.21 - 0.2 * rise(518, 18) + 0.2 * rise(550, 27);
      pan = 150 * rise(545, 29);
    } else if (f < 689) zoom = 1.05 - 0.04 * linear(578, 111);
    else zoom = 1.36 - 0.35 * rise(705, 36);
    const [x, y, w, h] = row.face || [408, 505, 264, 325];
    const midX = x + w / 2,
      midY = y + h / 2;
    dx = clamp((1 - zoom) * midX + pan, 1080 * (1 - zoom), 0);
    dy = clamp((1 - zoom) * midY + tilt, 1920 * (1 - zoom), 0);
    let extra = row.lift || 0;
    if (f >= 424 && f < 518) extra *= 1 - rise(470, 22);
    if (f >= 160 && f < 257) extra *= rise(173, 18);
    if (f >= 689 && f < 786) extra *= rise(708, 19);
    dy += extra;
    if (dy > 0 && row.edge) {
      const edge = ctx.createLinearGradient(dx, 0, dx + 1080 * zoom, 0);
      row.edge.forEach((rgb, i) =>
        edge.addColorStop(
          i / (row.edge.length - 1),
          "rgb(" + rgb.join(",") + ")",
        ),
      );
      ctx.fillStyle = edge;
      ctx.fillRect(0, 0, 1080, dy + 1);
    }
    cx = midX * zoom + dx;
    cy = midY * zoom + dy;
    fw = w * zoom;
    fh = h * zoom;
    const flash = Math.max(
      ...[283, 575, 686].map((t) => clamp(1 - Math.abs(f - t) / 4)),
    );
    camera.style.transform =
      "translate(" +
      (dx + 540 * (zoom - 1)) * scale +
      "px," +
      (dy + 960 * (zoom - 1)) * scale +
      "px) rotate(" +
      angle +
      "deg) scale(" +
      zoom +
      ")";
    camera.style.filter =
      "blur(" +
      (blur + 16 * flash) * scale +
      "px) brightness(" +
      (1 + flash * 1.3) +
      ")";
    return flash;
  }
  function live() {
    const flash = direct();
    // Keep the extended background behind the subject cutout.
    if (dy > 0 && row.edge) {
      const g = ctx.createLinearGradient(0, 0, 0, dy);
      g.addColorStop(0, "#180e052b");
      g.addColorStop(1, "#180e0500");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, 1080, dy);
    }
    if (f < 26) {
      group(
        () => stack(W.hook, 545, 436, 1050, 236, 3, 5, 19 * (1 - rise(9, 12))),
        0,
        0,
        0,
        1 + linear(19, 7) * 0.7,
        1 - linear(22, 4),
        13 * linear(19, 7),
      );
    } else if (f < 68) {
      const [a, b, c, title, curve] = W.eyes,
        p = rise(34, 10);
      group(
        () => {
          giant(title, 540, 854, 860, 997, gold, p);
          ctx.setLineDash([14, 9]);
          ctx.lineWidth = 3;
          ctx.strokeStyle = white;
          ctx.strokeRect(92, 322, 896, 1062);
          ctx.setLineDash([]);
          ctx.globalCompositeOperation = "source-atop";
          path(
            "M540 598L540 714 Q304 714 281 880 L374 880 202 1043 32 880 155 880 Q200 598 540 598",
            "#ffe333",
          );
        },
        0,
        0,
        0,
        1,
        p,
      );
      cutout();
      [a, b, c].forEach((s, i) =>
        group(
          () => {
            glow("#422006bb", 18);
            label(s, 163 + 377 * i, 253, 138, 57, white, "lite");
          },
          0,
          0,
          0,
          1,
          rise(26 + 3 * i, 4),
        ),
      );
      const sweep = rise(47, 12);
      group(
        () => arc([curve], 453, 870, 590, 118 - 94 * sweep, 98, 114, true),
        0,
        0,
        0,
        1,
        sweep,
        29 * (1 - sweep),
      );
    } else if (f < 160) {
      const [a, b, c, d, e, g, k] = W.care;
      halo([a, b], rise(68, 16));
      const move = rise(129, 18),
        tx = clamp(cx - fw * 0.59 - 164, 225, 395) - 65 * move;
      group(
        () => {
          glow("#160904c0", 30);
          label(c, 0, 0, 396, 216, white, "tall");
          label(d, 94, 207, 341, 213, white, "tall");
        },
        tx - 624 * (1 - rise(87, 16)),
        clamp(cy, 443, 821),
        0,
        1 + 0.58 * (1 - rise(90, 23)),
        rise(85, 10),
      );
      badge(259 + 570 * move, 953 + 11 * Math.sin(f * 0.26), move, e);
      group(
        () => {
          path("M210 1606 Q630 1500 988 938 Q685 1554 210 1606", gold);
          arc([g, k], -190, 150, 1620, 27, 40, 94, true);
        },
        0,
        170 * (1 - rise(119, 23)),
        0,
        1,
        rise(119, 18),
        12 * (1 - rise(119, 23)),
      );
    } else if (f < 257) {
      const s = W.offer,
        q = rise(229, 10);
      giant(s[5], 262, 608, 492, 268, gold, rise(188, 11));
      cutout();
      if (q) {
        strip(597, 102, -1240 * (1 - q));
        strip(910, 180, 1240 * (1 - q));
      }
      group(() => {
        glow("#10121ae0", 21);
        s.slice(0, 4).forEach((t, i) =>
          group(
            () =>
              label(
                t,
                190 + 22 * i,
                651 + i * 56,
                58 + t.length * 27,
                57,
                white,
                "lite",
              ),
            0,
            0,
            0,
            1,
            rise(168 + i * 3, 4),
          ),
        );
        label(s[4], 873, 792, 251 * rise(181, 9), 98, "#defaff");
      });
      giant(s[6], 780, 995, 406, 265, sun, rise(205, 11));
      [s[7], s[8]].forEach((v, i) => {
        const p = rise(225 + i * 10, 11);
        group(
          () => {
            glow("#150c09", 12);
            arc(
              [v],
              570,
              670,
              611 + i * 95,
              -67 * (1 - p),
              65 + i * 17,
              116,
              true,
            );
          },
          0,
          0,
          0,
          1,
          p,
          22 * (1 - p),
        );
      });
    } else if (f < 286) {
      W.fold.forEach((v, i) => {
        let p = rise(257 + 4 * i, 10);
        group(
          () => {
            ctx.transform(1, 0.26, -0.43, 0.83, 0, 0);
            glow("#28140e", 26);
            label(v, 0, 0, [511, 349, 786][i], 158);
          },
          511 - 820 * (1 - p),
          Math.max(850, cy + fh * 0.58) + i * 155,
          0,
          p,
          p,
          17 * (1 - p),
        );
      });
    } else if (f < 424) {
      const s = W.orbit;
      if (f >= 299) halo([s[0], s[1]], rise(299, 25));
      if (f < 380) {
        group(
          () => stack(s.slice(2, 4), 391, 913, 850, 206, 332, 9),
          0,
          600 * linear(355, 23),
          0,
          1,
          1 - linear(365, 15),
          14 * linear(345, 28),
        );
        const p = rise(357, 12);
        group(
          () => {
            path("M130 557 Q-400 854 1290 1712 Q-248 840 130 557", gold);
            label(s[4], 550, 1208, 726, 200, white, "bold", 28);
          },
          -300 * (1 - p),
          0,
          0,
          1,
          p,
        );
      }
      const phase = linear(380, 44);
      giant(
        s[5],
        360 - 530 * phase,
        253 + 790 * phase,
        531,
        246,
        gold,
        rise(359, 16),
      );
      if (f >= 380) beam(W.beam[0]);
    } else if (f < 518) {
      const s = W.growth,
        drift = rise(466, 31);
      const y = clamp(cy - fh * 0.68, 271, 623) - 500 * drift;
      group(
        () => giant(s[3], 0, 0, 887, 285, sun, rise(439, 18)),
        540 + 553 * (1 - rise(439, 17)),
        y,
        -31 * (1 - rise(439, 21)),
      );
      cutout();
      s.slice(0, 3).forEach((v, i) =>
        group(
          () => {
            glow("#231420", 12);
            label(v, 340 + 47 * i, y + 188 + 48 * i, 135, 55, white, "lite");
          },
          0,
          0,
          0,
          1,
          rise(427 + 4 * i, 5),
        ),
      );
      group(
        () => {
          const y = clamp(cy + fh * 0.7, 834, 1160);
          glow("#231420", 18);
          label(s[4], 285, y - 215, 145, 62);
          label(s[5], 851, y - 215, 145, 62);
          giant(s[6], 553, y, 854, 346, sun);
          label(s[7], 556, y + 229, 232, 75, white, "lite");
        },
        0,
        (1 - rise(476, 19)) * 765,
        0,
        1,
        rise(476, 18),
      );
    } else if (f < 578) {
      const s = W.trust,
        p = rise(518, 5),
        u = rise(540, 9);
      group(
        () => {
          path("M498 2020 Q112 1034 322 900 Q153 1117 659 2020", gold);
          stack(s.slice(0, 3), 343, 775, 975, 173, 519, 5);
        },
        -845 * u,
        0,
        0,
        1 + u,
        1 - u,
        28 * u,
      );
      group(
        () => {
          path("M226 1910 Q974 1060 835 412 Q1042 1008 226 1910", gold);
          arc([s[3]], 371, 795, 569, 69, 77, 172, true);
        },
        0,
        0,
        0,
        1,
        u * (1 - linear(554, 8)),
      );
      giant(s[4], 375, 192, 646, 235, gold, rise(543, 13));
      giant(s[5], 375, 457, 646, 235, gold, rise(552, 11));
      group(() => label(s[0], 353, 1044, 326, 142), 0, 0, 0, 1, rise(554, 9));
      fragments(p);
    } else if (f < 689) {
      cards();
    } else {
      const s = W.cta;
      const letters = [...s[3]],
        lw = 716 / Math.max(letters.length, 1);
      letters.forEach((v, i) => {
        const p = rise(725 + (14 * i) / letters.length, 10);
        giant(v, 182 + (i + 0.5) * lw, 318, lw * 0.9, 329 * p, gold, p);
      });
      cutout();
      s.slice(0, 3).forEach((v, i) =>
        group(
          () => {
            glow("#201009", 17);
            label(
              v,
              270 + 12 * i,
              663 + 52 * i,
              38 + 21 * v.length,
              48,
              white,
              "lite",
            );
          },
          0,
          0,
          0,
          1,
          rise(693 + 7 * i, 5),
        ),
      );
      s.slice(4).forEach((v, i) => {
        const p = rise(747 + i * 5, 11);
        group(
          () => {
            glow("#1a0b06e4", 32);
            label(v, 0, 0, [442, 414, 630, 840, 994][i], 163 + 13 * i);
          },
          [708, 714, 601, 509, 510][i] + 520 * (1 - p),
          868 + i * 172,
          0,
          1.3 - 0.3 * p,
          p,
          17 * (1 - p),
        );
      });
    }
    if (C.handle)
      social(
        f >= 286 && f < 518 ? 147 : 928,
        f >= 286 && f < 518 ? 1250 : 490,
        228,
        0.78,
      );
    if (flash)
      group(
        () => {
          ctx.fillStyle = "#fff7e8";
          ctx.fillRect(0, 0, 1080, 1920);
        },
        0,
        0,
        0,
        1,
        0.69 * flash,
      );
  }
  function draw(time) {
    const n = clamp(Math.round(time * 30), 0, C.frames.at(-1) - 1);
    const k = C.frames.findIndex((m) => m > n) - 1;
    f =
      base[k] +
      ((n - C.frames[k]) * (base[k + 1] - base[k])) /
        (C.frames[k + 1] - C.frames[k]);
    row = window.subject[n];
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, 1080, 1920);
    if (k < 11) live();
    else outro();
  }
  let time = 0;
  const clock = {
    get second() {
      return time;
    },
    set second(value) {
      time = value;
      draw(time);
    },
  };
  const tl = gsap.timeline({ paused: true });
  const duration = C.frames.at(-1) / 30;
  tl.to(clock, { second: duration, duration, ease: "none" }, 0);
  window.__timelines = { signal: tl };
  Promise.all([
    document.fonts.load("100px Display"),
    document.fonts.load("700 100px Body"),
    document.fonts.load("400 100px Body"),
  ]).then(() => draw(time));
})();
