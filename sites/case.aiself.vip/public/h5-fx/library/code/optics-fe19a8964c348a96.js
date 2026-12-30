var FX = (() => {
  var __defProp = Object.defineProperty;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };
  var __copyProps = (to, from, except, desc) => {
    if (from && typeof from === "object" || typeof from === "function") {
      for (let key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(to, key) && key !== except)
          __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
    }
    return to;
  };
  var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);

  // gallery-entry.js
  var gallery_entry_exports = {};
  __export(gallery_entry_exports, {
    energy: () => energy,
    entrySky: () => entrySky,
    goldClicks: () => goldClicks,
    lightmap: () => lightmap,
    mountLoom: () => mountLoom,
    mountPlanet: () => mountPlanet,
    paintChapter: () => paintChapter,
    prismHover: () => prismHover,
    prismScene: () => prismScene
  });

  // <define:__remotionFrames>
  var define_remotionFrames_default = { "22": [0, 0.18060424067023176, 0.3490127860959645, 0.49200291988418443, 0.6050081650338037, 0.6916085447511675, 0.7578697682613195, 0.8091199981439541, 0.8492988896292256, 0.8811851473075144, 0.9067341395059582, 0.9273415354455378, 0.9440231980258426, 0.9575338141012828, 0.9684451058060857, 0.9771980558287725, 0.9841384004342875, 0.9895412134485101, 0.9936282573045556, 0.9965804505964221, 0.9985469780785907, 0.9996520515739431, 1], "27": [0, 0.14762315240327123, 0.28902356958456626, 0.4162210779842158, 0.5241325240783308, 0.6122564320990358, 0.6831008746771198, 0.740014967794627, 0.7860375737823428, 0.8235854330531915, 0.8544910991342203, 0.8801272767157022, 0.9015258147692462, 0.919470400980167, 0.9345640285213392, 0.9472770361226291, 0.9579812270006585, 0.9669742535057053, 0.9744972266146772, 0.9807475878995914, 0.9858886384378598, 0.9900566821147094, 0.9933664459797072, 0.9959152410397452, 0.9977861912115156, 0.9990507649288597, 0.999770779146306, 1], "30": [0, 0.13300546035918004, 0.26164246297784427, 0.379945456760316, 0.48340840273478175, 0.5705524570790568, 0.6424813782166436, 0.7014884735450548, 0.7500042309120797, 0.7901392829586312, 0.8235854330531915, 0.8516572849072626, 0.8753679923376887, 0.895500571102487, 0.9126650372324369, 0.9273415354455378, 0.9399121775171102, 0.9506844213089077, 0.9599082890435966, 0.9677891390619882, 0.9744972266146772, 0.9801749332456542, 0.984942289801739, 0.988901238931326, 0.9921389573003322, 0.9947304694563922, 0.9967407228653531, 0.9982262492030456, 0.9992365050681505, 0.9998149621534427, 1], aperture: [0, 0.06469, 0.12959, 0.194019, 0.257179, 0.318226, 0.376369, 0.430974, 0.481625, 0.528143, 0.570552, 0.609028, 0.64384, 0.675303, 0.70374, 0.729467, 0.752774, 0.773925, 0.793155, 0.81067, 0.826653, 0.841263, 0.854639, 0.866903, 0.878161, 0.888508, 0.898027, 0.906789, 0.914861, 0.922298, 0.929154, 0.935473, 0.941296, 0.94666, 0.951599, 0.956142, 0.960317, 0.964149, 0.967659, 0.970868, 0.973796, 0.976459, 0.978873, 0.981053, 0.983012, 0.984762, 0.986315, 0.987681, 0.988871, 0.989893, 0.990755, 0.991467, 0.992035, 0.992466, 0.992766, 0.992942, 0.993, 0.996038, 0.997961, 0.99893, 0.999449, 0.99974, 0.9999, 0.999978, 1], pulse: [0, 686e-6, 5487e-6, 0.018519, 0.043896, 0.085734, 0.148148, 0.235254, 0.351166, 0.5, 0.648834, 0.764746, 0.851852, 0.914266, 0.956104, 0.981481, 0.994513, 0.999314, 1, 0.999992, 0.999933, 0.999772, 0.999461, 0.998946, 0.998179, 0.997109, 0.995684, 0.993855, 0.991571, 0.988781, 0.985435, 0.981481, 0.976871, 0.971552, 0.965475, 0.958588, 0.950842, 0.942185, 0.932568, 0.921939, 0.910248, 0.897444, 0.883477, 0.868297, 0.851852, 0.834092, 0.814967, 0.794425, 0.772417, 0.748892, 0.723798, 0.697087, 0.668706, 0.638607, 0.606736, 0.573046, 0.537484, 0.5, 0.462516, 0.426954, 0.393264, 0.361393, 0.331294, 0.302913, 0.276202, 0.251108, 0.227583, 0.205575, 0.185033, 0.165908, 0.148148, 0.131703, 0.116523, 0.102556, 0.089752, 0.078061, 0.067432, 0.057815, 0.049158, 0.041412, 0.034525, 0.028448, 0.023129, 0.018519, 0.014565, 0.011219, 8429e-6, 6145e-6, 4316e-6, 2891e-6, 1821e-6, 1054e-6, 539e-6, 228e-6, 67e-6, 8e-6, 0], resolve: [0, 0.011329, 0.041257, 0.084554, 0.136986, 0.195167, 0.256421, 0.318666, 0.38031, 0.440168, 0.497384, 0.551373, 0.60176, 0.648345, 0.691055, 0.729922, 0.765053, 0.796608, 0.824785, 0.849808, 0.871913, 0.891341, 0.908331, 0.923116, 0.935921, 0.946956, 0.956418, 0.964491, 0.971343, 0.977125, 0.981978, 0.986024, 0.989375, 0.99213, 0.994376, 0.99619, 0.99764, 0.998783, 0.999671, 1.000347, 1.000849, 1.001209, 1.001454, 1.001607, 1.001687, 1.001712, 1.001693, 1.001642, 1.001568, 1.001479, 1.001379, 1.001275, 1.001168, 1.001062, 1.00096, 1.000862, 1.000769, 1.000683, 1.000603, 1.00053, 1.000463, 1.000403, 1.000349, 1.000301, 1.000258, 1.00022, 1.000187, 1.000157, 1.000132, 1.00011, 1.000091, 1.000075, 1.000061, 1.000049, 1.000039, 1.000031, 1.000024, 1.000018, 1.000014, 1.00001, 1.000007, 1.000004, 1.000002, 1.000001, 0.999999, 0.999999, 0.999998, 0.999998, 0.999997, 0.999997, 0.999997, 0.999997, 0.999997, 0.999997, 0.999997, 0.999998, 0.999998, 0.999998, 0.999998, 0.999998, 0.999999], scatter: [0, 0.045154, 0.089457, 0.132725, 0.174791, 0.215508, 0.254759, 0.292454, 0.328535, 0.362971, 0.395757, 0.426912, 0.456471, 0.484482, 0.511005, 0.536105, 0.559852, 0.582317, 0.603571, 0.623684, 0.642723, 0.660752, 0.677834, 0.694026, 0.709382, 0.723953, 0.737788, 0.75093, 0.763421, 0.775298, 0.786599, 0.797355, 0.807599, 0.817357, 0.826658, 0.835526, 0.843983, 0.852052, 0.859752, 0.867103, 0.874121, 0.880822, 0.887223, 0.893337, 0.899178, 0.904758, 0.91009, 0.915183, 0.920049, 0.924697, 0.929136, 0.933376, 0.937424, 0.941289, 0.944976, 0.948494, 0.95185, 0.955048, 0.958095, 0.960997, 0.963759, 0.966386, 0.968883, 0.971254, 0.973503, 0.975636, 0.977655, 0.979565, 0.981369, 0.98307, 0.984673, 0.986179, 0.987592, 0.988916, 0.990151, 0.991302, 0.992371, 0.99336, 0.994271, 0.995107, 0.99587, 0.996562, 0.997185, 0.997741, 0.998231, 0.998658, 0.999023, 0.999327, 0.999573, 0.999762, 0.999895, 0.999974, 1], glide: [0, 1262e-6, 2767e-6, 4524e-6, 6544e-6, 8837e-6, 0.011414, 0.014287, 0.017469, 0.020973, 0.024812, 0.029001, 0.033553, 0.038486, 0.043813, 0.049553, 0.055721, 0.062335, 0.069412, 0.076971, 0.085028, 0.093601, 0.102706, 0.112359, 0.122574, 0.133363, 0.144737, 0.156701, 0.169259, 0.18241, 0.196146, 0.210455, 0.225318, 0.240709, 0.256594, 0.272934, 0.28968, 0.306779, 0.324172, 0.341797, 0.359588, 0.377478, 0.395403, 0.413297, 0.4311, 0.448758, 0.466218, 0.483438, 0.500377, 0.517005, 0.533293, 0.54922, 0.564771, 0.579934, 0.594701, 0.609067, 0.623032, 0.636597, 0.649764, 0.66254, 0.674929, 0.686939, 0.698578, 0.709855, 0.720779, 0.731359, 0.741605, 0.751525, 0.76113, 0.770429, 0.779431, 0.788144, 0.796579, 0.804743, 0.812644, 0.820291, 0.827692, 0.834855, 0.841785, 0.848491, 0.85498, 0.861257, 0.867329, 0.873202, 0.878883, 0.884376, 0.889686, 0.89482, 0.899782, 0.904577, 0.909209, 0.913684, 0.918004, 0.922174, 0.926199, 0.930082, 0.933826, 0.937436, 0.940914, 0.944264, 0.947489, 0.950592, 0.953576, 0.956444, 0.959198, 0.961842, 0.964377, 0.966806, 0.969132, 0.971357, 0.973483, 0.975512, 0.977447, 0.979288, 0.981039, 0.982701, 0.984276, 0.985766, 0.987173, 0.988497, 0.989741, 0.990907, 0.991995, 0.993008, 0.993946, 0.994812, 0.995606, 0.99633, 0.996985, 0.997572, 0.998093, 0.998548, 0.998939, 0.999268, 0.999534, 0.999739, 0.999885, 0.999971, 1] };

  // atlas/spin.js
  function inertia() {
    let q = [1, 0, 0, 0], v = [0, 0, 0], last = 0, down = false, age = 10;
    let matrix = null;
    function rotate(x, y, z) {
      const a = Math.hypot(x, y, z);
      if (a < 1e-7) return;
      const k = Math.sin(a / 2) / a, w = Math.cos(a / 2), [r, i, j, h] = q;
      x *= k;
      y *= k;
      z *= k;
      q = [w * r - x * i - y * j - z * h, w * i + x * r + y * h - z * j, w * j - x * h + y * r + z * i, w * h + x * j - y * i + z * r];
    }
    function refresh() {
      const length = Math.hypot(...q);
      const [w, x, y, z] = q = q.map((v2) => v2 / length);
      matrix = [
        1 - 2 * (y * y + z * z),
        2 * (x * y - w * z),
        2 * (x * z + w * y),
        2 * (x * y + w * z),
        1 - 2 * (x * x + z * z),
        2 * (y * z - w * x),
        2 * (x * z - w * y),
        2 * (y * z + w * x),
        1 - 2 * (x * x + y * y)
      ];
    }
    function start(t) {
      down = true;
      last = t;
      age = 0;
      v = [0, 0, 0];
    }
    function pull(dx, dy, x, y, t) {
      if (!down || !Number.isFinite(dx + dy + x + y)) return;
      const dt = Math.max(8e-3, Math.min(0.1, (t - last) * 1e-3));
      const a = [-dy * 1.12, dx * 1.12, 0.59 * (x * dy - y * dx)];
      rotate(...a);
      refresh();
      const f = 1 - Math.exp(-dt * 38);
      v = v.map((n, i) => n + (a[i] / dt - n) * f);
      last = t;
    }
    function finish2(t, cancel = false) {
      if (!down) return;
      down = false;
      age = 0;
      const damp = cancel ? 0 : Math.min(1, 6.7 / (Math.hypot(...v) || 1)) * Math.exp(-Math.max(0, t - last - 40) / 57);
      v = v.map((n) => n * damp);
    }
    function advance(dt) {
      if (down || !matrix || dt <= 0) return matrix;
      age += dt;
      const drag = Math.exp(-dt * 2.84);
      rotate(...v.map((n) => n * (1 - drag) / 2.84));
      v = v.map((n) => n * drag);
      if (age > 0.84) {
        const sign = q[0] < 0 ? -1 : 1;
        const k = 1 - Math.exp(-dt * 1.19 * Math.min(1, (age - 0.84) * 1.7));
        q = q.map((n, i) => n + (i === 0 ? sign - n : -n) * k);
        if (Math.hypot(q[1], q[2], q[3]) < 9e-4) {
          q = [1, 0, 0, 0];
          matrix = null;
          return null;
        }
      }
      refresh();
      return matrix;
    }
    return {
      start,
      pull,
      finish: finish2,
      advance,
      get held() {
        return down;
      },
      get rate() {
        return down ? 0 : Math.min(1, age * 1.65);
      },
      get moving() {
        return down || age < 1.25;
      }
    };
  }

  // atlas/mobius.js
  var PERIOD = 36;
  var TAU = 2 * Math.PI;
  var sin = Math.sin;
  var cos = Math.cos;
  var clamp = (x) => x < 0 ? 0 : x > 1 ? 1 : x;
  var shine = (x) => 1 / (1 + x * x);
  var expose = (x) => x < 211 ? 0.985 * x : 207.835 + (x - 211) / (1.015 + 0.016 * (x - 211));
  function mul(a, b) {
    const c = [];
    for (let j = 0; j < 9; j++) {
      const r = 3 * Math.floor(j / 3), k = j % 3;
      c[j] = a[r] * b[k] + a[r + 1] * b[k + 3] + a[r + 2] * b[k + 6];
    }
    return c;
  }
  function view(a, b, c, drag) {
    const v = mul(
      [cos(c), -sin(c), 0, sin(c), cos(c), 0, 0, 0, 1],
      mul([cos(b), 0, sin(b), 0, 1, 0, -sin(b), 0, cos(b)], [1, 0, 0, 0, cos(a), -sin(a), 0, sin(a), cos(a)])
    );
    return drag ? mul(drag, v) : v;
  }
  function section(u, phi, m) {
    const c = cos(u), s = sin(u), d = cos(u * 2);
    const x = 276 * s * (1 - 0.19 * c * c), y = -108 * sin(2 * u), z = 106 * c;
    const dx = 276 * c * (1.38 - 0.57 * c * c), dy = -216 * d, dz = -106 * s;
    const r = Math.sqrt(dx * dx + dy * dy), l = Math.sqrt(r * r + dz * dz);
    const nx = -dy / r, ny = dx / r, bx = -dx / r * dz / l, by = -dy / r * dz / l, bz = r / l;
    const a = 0.5 * u - 0.264 * s + 0.077 + 0.202 * sin(2 * phi - u + 0.24) + 0.049 * sin(2 * u + phi * 3);
    const p = cos(a), q = sin(a), wx = nx * p + bx * q, wy = ny * p + by * q, wz = bz * q;
    const gx = bx * p - nx * q, gy = by * p - ny * q, gz = bz * p;
    const f = [x, y, z, wx, wy, wz, gx, gy, gz];
    for (let i = 0; i < 9; i += 3) {
      const X = f[i], Y = f[i + 1], Z = f[i + 2];
      f[i] = m[0] * X + m[1] * Y + m[2] * Z;
      f[i + 1] = m[3] * X + m[4] * Y + m[5] * Z;
      f[i + 2] = m[6] * X + m[7] * Y + m[8] * Z;
    }
    f[9] = 32.2 + 3.2 * cos(2 * u + 0.48) + 1.6 * sin(u - phi * 2);
    f[10] = cos(0.5 * u) * 4.5;
    return f;
  }
  function blaze(g, x, y, rad, hue, opacity) {
    g.save();
    g.translate(x, y);
    g.globalCompositeOperation = "lighter";
    g.globalAlpha = opacity;
    const fill = g.createRadialGradient(0, 0, 0, 0, 0, rad);
    fill.addColorStop(0, "#fffce8");
    fill.addColorStop(0.11, "#fff5c5c4");
    fill.addColorStop(0.34, hue + "56");
    fill.addColorStop(1, hue + "00");
    g.fillStyle = fill;
    g.fillRect(-rad, -rad, rad * 2, rad * 2);
    g.fillStyle = "#fff8d6";
    g.beginPath();
    for (let j = 0; j < 8; j++) {
      const a = TAU * j / 8, k = j % 2 ? 0.063 : j % 4 === 0 ? 0.84 : 1.48;
      g.lineTo(rad * cos(a) * k, rad * sin(a) * k);
    }
    g.fill();
    g.scale(3, 0.044);
    g.fillStyle = fill;
    g.fillRect(-rad, -rad, rad * 2, rad * 2);
    g.restore();
  }
  function sculpture(small, fast = false) {
    const k = fast ? 0.55 : small ? 0.92 : 1.15;
    const W = Math.round(840 * k), H = Math.round(660 * k), cx = W / 2, cy = H / 2;
    const image = document.createElement("canvas");
    image.width = W;
    image.height = H;
    const g = image.getContext("2d"), data = g.createImageData(W, H), rgba = data.data;
    const depth = new Float32Array(W * H);
    const N = fast ? 132 : small ? 196 : 256;
    const half = fast ? [0, 0.115, 0.24, 0.33, 0.45, 0.59, 0.66, 0.71, 0.76, 0.82, 0.88, 0.946, 1] : [0, 0.061, 0.122, 0.183, 0.244, 0.305, 0.366, 0.427, 0.488, 0.549, 0.61, 0.646, 0.68, 0.709, 0.745, 0.78, 0.808, 0.85, 0.899, 0.932, 0.969, 1];
    const cuts = half.slice(1).reverse().map((v) => -v).concat(half);
    const stride = 6 * cuts.length, buf = new Float32Array(stride * 2);
    function tri(a, b, c) {
      const x0 = buf[a], y0 = buf[a + 1], x1 = buf[b], y1 = buf[b + 1], x2 = buf[c], y2 = buf[c + 1];
      const ax = x1 - x0, ay = y1 - y0, bx = x2 - x0, by = y2 - y0, D = ax * by - ay * bx;
      if (Math.abs(D) < 1e-4) return;
      const xMin = Math.max(0, Math.ceil(Math.min(x0, x1, x2))), xMax = Math.min(W - 1, Math.floor(Math.max(x0, x1, x2)));
      const yMin = Math.max(0, Math.ceil(Math.min(y0, y1, y2))), yMax = Math.min(H - 1, Math.floor(Math.max(y0, y1, y2)));
      const du = by / D, dv = -ay / D, su = -bx / D, sv = ax / D;
      const z = buf[a + 2], uz = buf[b + 2] - z, vz = buf[c + 2] - z;
      for (let y = yMin; y <= yMax; y++) {
        let u = (xMin - x0) * du + (y - y0) * su, v = (xMin - x0) * dv + (y - y0) * sv;
        let idx = y * W + xMin;
        for (let x = xMin; x <= xMax; x++, idx++, u += du, v += dv) {
          if (u < -1e-4 || v < -1e-4 || u + v > 1.0001) continue;
          const d = z + u * uz + v * vz;
          if (d <= depth[idx]) continue;
          depth[idx] = d;
          const j = idx * 4, base = 1 - u - v;
          rgba[j] = buf[a + 3] * base + u * buf[b + 3] + v * buf[c + 3];
          rgba[j + 1] = buf[a + 4] * base + u * buf[b + 4] + v * buf[c + 4];
          rgba[j + 2] = buf[a + 5] * base + u * buf[b + 5] + v * buf[c + 5];
          rgba[j + 3] = 255;
        }
      }
    }
    function draw(t, surge, drag, spot, orientation, poseTime = t) {
      const p = poseTime * TAU / PERIOD, flow = t * TAU / PERIOD;
      const M = view(
        0.012 + 0.088 * sin(3 * p - 0.4),
        0.126 * sin(2 * p + 0.28) + drag * 0.44,
        -0.116 + 0.049 * sin(2 * p + 0.25) + 0.022 * sin(3 * p),
        orientation
      );
      const curve = [], wave = flow * 4 - 1.48;
      let reach = 0;
      for (let i = 0; i <= N; i++) {
        const frame = section(i / N * TAU, p, M);
        curve.push(frame);
        for (const side of [-1, 0, 1]) {
          const h = side === 0 ? frame[10] : 0;
          const Y = frame[1] + frame[4] * frame[9] * side + frame[7] * h;
          const Z = frame[2] + frame[5] * frame[9] * side + frame[8] * h;
          reach = Math.max(reach, Math.abs(Y) * 1750 / (1750 - Z));
        }
      }
      const fit = Math.min(1, (small ? 204 : 247) / reach);
      depth.fill(-1e4);
      rgba.fill(0);
      const spotX = spot.x / (small ? 1.095 : 0.929), spotY = spot.y / (small ? 1.095 : 0.929);
      for (let i = 0; i <= N; i++) {
        const u = i / N * TAU, F = curve[i], base = (i & 1) * stride;
        const [x, y, z, wx, wy, wz, gx, gy, gz, span, camber] = F;
        const chord = u - wave, halfCycle = cos(0.5 * u), daylight = 0.5 + 0.5 * cos(2 * u - wave);
        const local = cos(chord * 2 + flow * 3);
        const phase = 0.35 * sin(u * 4 - wave * 2) + 0.16 * cos(9 * u + wave);
        const lobe = 0.5 + 0.5 * cos(2.7 * wx * halfCycle + 2.9 * gy * halfCycle + 2 * gz * gz - 1);
        const axis = sin(u + 0.3);
        const spectrum = clamp(0.46 + 0.33 * axis + 0.2 * sin(u * 3 - wave) + 0.12 * gz * gz);
        const under = clamp(0.81 + 156e-5 * z + 37e-5 * x);
        const fromHand = spot.amount * shine((x - spotX) / 68) * shine((y - spotY) / 68);
        const caustic = (0.5 + 0.5 * cos(3 * u - wave * 2 + 0.18 * local)) ** 18;
        const fire = (0.5 + 0.5 * cos(u - wave)) ** 22 + 0.54 * (0.5 + 0.5 * cos(u - wave + Math.PI)) ** 27;
        const gilt = clamp(0.3 + 0.3 * daylight + 0.2 * lobe + 0.22 * Math.abs(wz) + 0.33 * fire + 0.54 * fromHand);
        const edge = clamp(0.5 + 0.5 * sin(7 * u + phase + 5 * flow));
        for (let j = 0; j < cuts.length; j++) {
          const v = cuts[j], h = Math.abs(v), w = v * span, hh = camber * (1 - v * v);
          const Z = z + w * wz + hh * gz, scale = k * fit * 1750 / (1750 - Z);
          const ix = base + 6 * j;
          buf[ix] = cx + (x + w * wx + hh * gx) * scale;
          buf[ix + 1] = cy + (y + w * wy + hh * gy) * scale;
          buf[ix + 2] = Z;
          const glancing = Math.abs(gz - 0.28 * v * halfCycle * wz);
          const glint = shine(7.2 * (glancing - 0.7 + 0.18 * sin(3 * u - wave)));
          const kiss = v * wz, sheen = 0.3 + 0.7 * shine((h - 0.32 - 0.25 * local) * 6);
          const gleam = (0.46 + 0.54 * cos(8 * u + v * halfCycle * 11 + phase - wave * 2)) ** 4;
          const thread = (0.5 + 0.5 * cos(v * halfCycle * 22 + v * sin(u * 0.5) * 18 + phase * 4 + u * 5 - wave)) ** 5;
          const pearl = under * (0.42 + 0.54 * sheen + 0.22 * daylight + 0.33 * thread);
          const hue = clamp(spectrum + 0.16 * kiss + 0.14 * (v * (halfCycle + 0.27 * sin(u * 0.5) * local)));
          let R, G, B;
          if (h <= 0.648) {
            const pool = (1 - 0.36 * glancing) * (0.45 + 0.55 * pearl);
            const foam = pearl * (0.24 * gleam + 0.29 * thread + 0.2 * glint + 0.21 * caustic + 0.32 * fire) + fromHand * 0.84;
            const pearlLine = shine(15 * (v * (halfCycle + 0.27 * sin(u * 0.5) * local) - 0.21 * sin(u * 3 - wave + phase)));
            const line = 0.46 * pearlLine + 0.17 * thread + surge * 0.28;
            R = 8 + pearl * (24 + 119 * (1 - hue) + 44 * sheen) + foam * 95 + 95 * line;
            G = 5 + pearl * (13 + 67 * hue + 35 * sheen) + foam * 125 + 108 * line;
            B = 31 + pool * (56 + 125 * hue) + foam * 120 + 106 * line;
            if (h > 0.62) {
              R *= 0.56;
              G *= 0.48;
              B *= 0.54;
            }
          } else {
            const ridge = h < 0.69 ? 0.88 : h < 0.72 ? 1.48 : h < 0.765 ? 0.46 : h < 0.8 ? 0.15 : h < 0.83 ? 0.48 : h < 0.87 ? 0.93 : h < 0.913 ? 1.17 : h < 0.95 ? 0.55 : h < 0.99 ? 1.42 : 0.65;
            const metal = gilt * ridge * under;
            const sun = (0.44 * glint + 0.37 * edge + 0.62 * fire + 0.25 * fromHand + 0.21 * sheen) * ridge;
            R = 48 + 242 * metal + 87 * sun;
            G = 19 + 168 * metal + 92 * sun;
            B = 16 + 57 * metal + 66 * sun + 34 * hue;
            if (h > 0.96 || h > 0.701 && h < 0.72) {
              R += 65;
              G += 45;
              B += 42;
            }
          }
          const hit = (0.37 * caustic + 0.48 * fire + fromHand) * (0.4 + 0.66 * shine((h - 0.86) * 4)) + 0.24 * surge;
          buf[ix + 3] = expose(R + hit * 136);
          buf[ix + 4] = expose(G + hit * 106);
          buf[ix + 5] = expose(B + hit * 71);
        }
        if (i) {
          const prev = stride - base;
          for (let j = 0; j < stride - 6; j += 6) {
            const a = base + j, b = prev + j;
            tri(a, b, a + 6);
            tri(b, b + 6, a + 6);
          }
        }
      }
      g.putImageData(data, 0, 0);
      function project(f, v, offset = 0) {
        const h = f[10] * (1 - v * v), w = offset + f[9] * v;
        const Z = f[2] + w * f[5] + h * f[8], scale = k * fit * 1750 / (1750 - Z);
        const X = cx + (f[0] + w * f[3] + h * f[6]) * scale, Y = cy + (f[1] + w * f[4] + h * f[7]) * scale;
        return [X, Y, Z, X > 0 && X < W - 1 && Y > 0 && Y < H - 1 && depth[Math.round(Y) * W + Math.round(X)] < Z + 7];
      }
      g.save();
      g.lineCap = "round";
      g.globalCompositeOperation = "lighter";
      let pen = false;
      g.beginPath();
      for (const f of curve) {
        const [x, y, z, visible] = project(f, 0);
        if (!visible || Math.abs(f[8]) > 0.25) {
          pen = false;
          continue;
        }
        if (pen) g.lineTo(x, y);
        else g.moveTo(x, y);
        pen = true;
      }
      g.lineWidth = 1.64 * k;
      g.strokeStyle = "rgba(255,191,99,.54)";
      g.stroke();
      for (let j = 0; j < (fast ? 3 : 5); j++) {
        let first = true;
        g.beginPath();
        for (let i = 0; i <= 2 * N; i++) {
          const u = TAU * i / N, side = i < N ? 1 : -1, f = curve[i < N ? i : i - N];
          let v = j === 0 ? 0.976 : j === 1 ? 0.69 : j === 2 ? 1.176 : j === 3 ? 0.115 : 0.45;
          if (j > 1) v += sin(u * 2 - wave + j * 0.8) * 0.059 + 0.045 * sin(u * 5 + wave + j);
          const [X, Y, Z, visible] = project(f, v * side);
          if (!visible) {
            first = true;
            continue;
          }
          if (first) g.moveTo(X, Y);
          else g.lineTo(X, Y);
          first = false;
        }
        g.lineWidth = k * [1.52, 1.23, 1.1, 1.06, 0.81][j];
        g.strokeStyle = ["#ffde8699", "#ffe7a072", "#ffce7078", "#b7f0ff72", "#ffd4986e"][j];
        g.stroke();
      }
      for (let j = 0; j < 4; j++) {
        const t0 = (flow * 4 + j * Math.PI + 0.25 + (j % 2 ? 0.4 : 0) + (j > 1 ? 0.24 : 0)) % (2 * TAU);
        const sign = t0 < TAU ? 1 : -1, u = t0 % TAU;
        const f = section(u, p, M);
        const [X, Y, Z, visible] = project(f, sign * (j % 2 ? 0.715 : 0.962));
        if (visible) blaze(g, X, Y, (j % 2 ? 13 : 21) * k, j % 2 ? "#8bceff" : "#ffad44", clamp(0.74 + 17e-4 * Z + 0.13 * spot.amount));
      }
      g.restore();
      return image;
    }
    return { draw, radius: 320 };
  }

  // atlas/mobiusLight.js
  function energy(canvas, plate, host) {
    const out = canvas.getContext("2d", { alpha: true });
    if (!out) return { set() {
    }, destroy() {
    } };
    const W = 1672, H = 941, cycle = 4096, mask = cycle - 1, TAU3 = Math.PI * 2, clamp5 = (x) => x < 0 ? 0 : x > 1 ? 1 : x;
    const cos5 = new Float32Array(cycle), thin = new Float32Array(cycle);
    for (let i = 0; i < cycle; i++) {
      let a = 0.5 + 0.5 * Math.cos(TAU3 * i / cycle);
      cos5[i] = a;
      thin[i] = a ** 32;
    }
    const layer = (w, h) => {
      let c = document.createElement("canvas");
      c.width = w;
      c.height = h;
      return c;
    };
    const small = canvas.clientWidth < 850 || matchMedia("(pointer:coarse)").matches;
    const spin = inertia();
    let globe = sculpture(small), poseTime = 0, slow = 0, lightMode = false;
    const DPR = () => Math.min(small ? lightMode ? 1.52 : 2.35 : 3, window.devicePixelRatio || 1);
    const stage = layer(W, H), bg = stage.getContext("2d");
    const night = bg.createLinearGradient(0, 70, 0, 706);
    night.addColorStop(0, "#050309");
    night.addColorStop(0.6, "#030106");
    night.addColorStop(1, "#000000");
    bg.fillStyle = night;
    bg.fillRect(0, 0, W, H);
    bg.drawImage(plate, 0, 704, W, H - 704, 0, 704, W, H - 704);
    const foot = bg.getImageData(0, 704, W, 179), rgba = foot.data;
    const ease2 = (t) => {
      const x = clamp5(t);
      return x * x * (3 - 2 * x);
    };
    for (let y = 704; y < 781; y++) for (let x = 0; x < W; x++) {
      const p = ((y - 704) * W + x) * 4, mir = ((1580 - y - 704) * W + x) * 4;
      const middle = ease2((x - 446) / 124) * ease2((1162 - x) / 106);
      const mix2 = middle * ease2((780 - y) / 15), alpha = ease2((y - 704) / 46);
      const fall = ease2((y - 720) / 45);
      for (let c = 0; c < 3; c++) {
        rgba[p + c] = alpha * ((1 - mix2) * rgba[p + c] + mix2 * rgba[mir + c] * fall * 0.84);
      }
    }
    bg.putImageData(foot, 0, 704);
    function glow(ctx, x, y, rx, ry, colour, power) {
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(rx, ry);
      const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
      g.addColorStop(0, "rgba(" + colour + "," + power + ")");
      g.addColorStop(0.32, "rgba(" + colour + "," + power * 0.52 + ")");
      g.addColorStop(1, "rgba(" + colour + ",0)");
      ctx.fillStyle = g;
      ctx.fillRect(-1, -1, 2, 2);
      ctx.restore();
    }
    bg.globalCompositeOperation = "lighter";
    glow(bg, 660, 527, 327, 309, "210,59,22", 0.103);
    glow(bg, 985, 511, 321, 317, "134,54,238", 0.12);
    glow(bg, 774, 770, 343, 44, "250,87,84", 0.118);
    glow(bg, 918, 770, 292, 42, "158,92,241", 0.141);
    const glowMap = layer(130, 104), gg = glowMap.getContext("2d");
    const bloom = layer(200, 160), bc = bloom.getContext("2d");
    const ports = small ? [[239, 344], [259, 497], [242, 656], [1426, 344], [1410, 498], [1428, 664]] : [[425, 342], [434, 506], [436, 662], [1251, 345], [1252, 551], [1253, 698]];
    const centreX = 833, centreY = small ? 485 : 494;
    const warm = "255,158,55", cool = "170,149,255";
    const size = small ? 1.095 : 0.929, dock = small ? 319 : 269;
    glow(bg, 635, 495, 376, 282, "255,142,36", 0.079);
    glow(bg, 1020, 428, 389, 310, "92,106,247", 0.116);
    for (let i = 0; i < 18; i++) {
      const x = centreX + Math.sin(i * 2.399963) * (i * 39 % 408 + 72);
      const y = centreY + Math.cos(i * 2.399963) * (i * 73 % 199 + 62);
      const radius = i % 7 === 0 ? 1.9 : 0.92;
      bg.fillStyle = i % 2 ? "#ffe3ae61" : "#dddffb57";
      bg.beginPath();
      bg.arc(x, y, radius, 0, TAU3);
      bg.fill();
    }
    function connections(t, hot, impact, y) {
      out.lineCap = "round";
      for (let k = 0; k < 6; k++) {
        const right = k >= 3, [x0, y0] = ports[k], rgb = right ? cool : warm;
        const x1 = centreX + (right ? 1 : -1) * dock, y1 = y;
        const path = new Path2D();
        path.moveTo(x0, y0);
        const handle = (x1 - x0) * 0.56;
        path.bezierCurveTo(x0 + handle, y0, x1 - handle, y1, x1, y1);
        const g = out.createLinearGradient(x0, y0, x1, y1);
        const peak = k === hot && impact > 0 ? 1 - impact : k === chosen && !page ? t * 0.72 % 1 : (t * (right ? 7 : 6) / PERIOD + 0.21 * (k % 3) + 0.1 * right) % 1;
        const held = k === chosen && !page && live;
        const flare = hot === k ? Math.max(impact, held ? 0.61 : 0) : 0;
        g.addColorStop(0, "rgba(" + rgb + ",.87)");
        g.addColorStop(Math.max(0, peak - 0.21), "rgba(" + rgb + ",.78)");
        g.addColorStop(peak, "rgba(255,237,255," + (0.85 + 0.15 * flare) + ")");
        g.addColorStop(Math.min(1, peak + 0.13), "rgba(" + rgb + ",.87)");
        g.addColorStop(1, "rgb(" + rgb + ")");
        if (held) {
          g.addColorStop(Math.max(0, peak - 0.26), right ? "#b889ff" : "#ff7d35");
          g.addColorStop(Math.max(0, peak - 0.11), right ? "#83dfff" : "#ffb573");
          g.addColorStop(peak, "#fffac7");
          g.addColorStop(Math.min(1, peak + 0.08), "#ff87ee");
          g.addColorStop(Math.min(1, peak + 0.23), "rgb(" + rgb + ")");
        }
        out.strokeStyle = g;
        out.globalAlpha = 0.061 + 0.029 * flare;
        out.lineWidth = 6 + 4 * flare;
        out.stroke(path);
        out.globalAlpha = 0.816 + 0.18 * flare;
        out.lineWidth = 1.45 + 0.95 * flare;
        out.stroke(path);
        out.globalAlpha = 1;
        glow(out, x0, y0, 15, 15, rgb, 0.62 + 0.26 * flare);
        out.fillStyle = right ? "#ebc9fa" : "#ffd798";
        out.beginPath();
        out.arc(x0, y0, 3.65, 0, TAU3);
        out.fill();
      }
      for (const side of [-1, 1]) {
        const x = centreX + side * dock, rgb = side > 0 ? cool : warm, py2 = y;
        const path = out.createLinearGradient(x, py2, x - side * 12, py2);
        path.addColorStop(0, "rgba(" + rgb + ",.96)");
        path.addColorStop(1, "rgba(" + rgb + ",0)");
        out.strokeStyle = path;
        out.lineWidth = 1.75;
        out.beginPath();
        out.moveTo(x, py2);
        out.lineTo(x - side * 12, py2);
        out.stroke();
        glow(out, x, py2, 64, 21, rgb, 0.39);
        glow(out, x, py2, 14, 12, rgb, 0.56);
      }
    }
    const ribbon = layer(830, 112), rg = ribbon.getContext("2d", { willReadFrequently: true });
    rg.drawImage(stage, 0, 727, W, 214, 0, 0, 830, 112);
    const wave = rg.getImageData(0, 0, 830, 112), wp = wave.data, phase = new Int32Array(830), wv = new Float32Array(wp.length / 4);
    for (let i = 0; i < 830; i++) {
      phase[i] = cycle * (i / 830 * 1.6);
      for (let j = 0; j < 112; j++) {
        let a = j * 830 + i;
        wv[a] = clamp5((Math.max(wp[a * 4], wp[a * 4 + 2]) - 8) / 145) * clamp5(j / 18);
        wp[a * 4 + 3] = 255;
      }
    }
    let chosen = -1, node = -1, page = 0, live = false, raf = 0, last = 0, elapsed = 0.08, hit = -10, aim = 0, drag = 0, painted = false;
    function resize() {
      const k = Math.min(1.12, Math.max(0.38, (canvas.clientWidth || 900) * DPR() / W));
      if (canvas.width === Math.round(W * k) && canvas.height === Math.round(H * k)) return;
      canvas.width = Math.round(W * k);
      canvas.height = Math.round(H * k);
      out.setTransform(canvas.width / W, 0, 0, canvas.height / H, 0, 0);
      if (painted) render(elapsed);
    }
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(resize) : null;
    if (ro) ro.observe(canvas);
    else window.addEventListener("resize", resize);
    resize();
    const focus = { x: 0, y: 0, amount: 0 };
    let px = 0, py = 0, level = 0, lastTick = 0;
    function move(e) {
      if (e.pointerType === "touch" || e.pointerType === "pen") return;
      if (!live || page) {
        leave();
        return;
      }
      const box = canvas.getBoundingClientRect();
      if (!box.width || !box.height) return;
      px = (e.clientX - box.left) * W / box.width - centreX;
      py = (e.clientY - box.top) * H / box.height - centreY;
      aim = (clamp5((px + centreX) / W) - 0.5) * 0.32;
      level = e.target.closest?.("nav,.topTools,.tabs,.counts") ? 0 : ease2((dock + 44 - Math.hypot(px, py)) / 56);
      if (focus.amount < 0.01) {
        focus.x = px;
        focus.y = py;
      }
    }
    function contact(x, y) {
      if (!live || page) return;
      const box = canvas.getBoundingClientRect();
      if (!box.width || !box.height) return;
      const a = (x - box.left) * W / box.width - centreX, b = (y - box.top) * H / box.height - centreY;
      const scale = Math.min(1, dock / Math.max(1, Math.hypot(a, b)));
      px = a * scale;
      py = b * scale;
      level = 1;
      aim = px / 710;
      if (focus.amount < 0.01) {
        focus.x = px;
        focus.y = py;
      }
    }
    function leave() {
      aim = level = 0;
    }
    host.addEventListener("pointermove", move, { passive: true });
    host.addEventListener("pointerleave", leave);
    host.addEventListener("pointercancel", leave);
    window.addEventListener("blur", leave);
    window.addEventListener("scroll", leave, { passive: true });
    const falloff = out.createLinearGradient(0, 682, 0, 941);
    falloff.addColorStop(0, "rgba(5,3,9,0)");
    falloff.addColorStop(0.36, "rgba(5,3,9,.115)");
    falloff.addColorStop(1, "rgba(5,3,9,.25)");
    function render(t) {
      const dt = Math.max(0, Math.min(0.12, t - lastTick));
      lastTick = t;
      focus.amount += ((page ? 0 : level) - focus.amount) * (1 - Math.exp(-dt * 8.8));
      focus.x += (px - focus.x) * (1 - Math.exp(-dt * 24));
      focus.y += (py - focus.y) * (1 - Math.exp(-dt * 24));
      const spot = focus;
      const orientation = spin.advance(dt);
      poseTime += dt * spin.rate;
      const a = t * TAU3 / PERIOD, turn2 = t * 4 / PERIOD * cycle + drag * cycle | 0, reverse = t * 5 / PERIOD * cycle - drag * cycle | 0;
      const surge = clamp5(1 - (t - hit) * 0.88), air = 3.5 * Math.sin(a * 3), y = centreY + air;
      out.globalCompositeOperation = "source-over";
      out.globalAlpha = 1;
      out.drawImage(stage, 0, 0);
      out.globalCompositeOperation = "lighter";
      const orbit = globe.draw(t, surge, drag, spot, orientation, poseTime);
      connections(t, node, surge, y);
      gg.clearRect(0, 0, 130, 104);
      gg.drawImage(orbit, 0, 0, 130, 104);
      bc.clearRect(0, 0, 200, 160);
      bc.filter = "blur(3.2px)";
      bc.drawImage(glowMap, 10, 8, 180, 144);
      out.save();
      out.translate(centreX, y);
      out.scale(size, size);
      out.globalAlpha = 0.298 + 0.09 * spot.amount;
      out.drawImage(bloom, -466.666, -366.666, 933.333, 733.333);
      out.globalAlpha = 1;
      out.globalCompositeOperation = "source-over";
      out.drawImage(orbit, -420, -330, 840, 660);
      out.globalCompositeOperation = "lighter";
      out.globalAlpha = 0.041;
      out.drawImage(bloom, -466.666, -366.666, 933.333, 733.333);
      out.restore();
      out.globalAlpha = 1;
      out.globalCompositeOperation = "lighter";
      for (const j of [-1, 1]) {
        const x = centreX + j * dock;
        glow(out, x, y, 36, 13, j > 0 ? cool : warm, 0.39);
        glow(out, x, y, 8, 6, "255,236,213", 0.49);
      }
      glow(out, 820 + 63 * Math.sin(a), 786, 176, 18, "240,165,253", 0.24 + 0.05 * Math.cos(3 * a));
      for (let i = 0; i < 830; i++) {
        const p = i / 830, f = phase[i], s = cos5[f - turn2 * 2 & mask], m = cos5[f * 2 + reverse & mask];
        const y0 = 25 + p * 5 + 6 * Math.sin(p * TAU3 * 1.8 + 6 * a), y1 = 37 + 13 * Math.cos(p * TAU3 * 1.35 - 5 * a), y2 = 85 - 25 * Math.cos(p * TAU3 + 0.7 * Math.sin(a * 3)) + 8 * Math.sin(5 * a + p * 12);
        const a0 = 54 + 157 * s, a1 = 50 + 149 * (1 - s), peak = Math.sin(p * 3.14159) ** 4;
        for (let j = 0; j < 112; j++) {
          const a2 = j * 830 + i, b = a2 * 4;
          const edge = thin[(j - y2) * 49 + 2e4 + 480 & mask];
          const h1 = (j - y0) / 1.4, h2 = (j - y1) / 1.15, h3 = (j - y2) / 1.15;
          const gleam = ((1 / (1 + h1 * h1) + 0.73 / (1 + h2 * h2)) * peak + 0.94 / (1 + h3 * h3)) * clamp5(j / 13);
          const val = wv[a2] * (s * 0.53 + m * 0.24 + edge * 0.55) + gleam * (0.46 + 0.52 * s);
          wp[b] = (255 - 109 * p) * val + a0 * gleam * 0.49;
          wp[b + 1] = (46 + 82 * s + 47 * m) * val + gleam * 109;
          wp[b + 2] = (63 + 194 * p) * val + a1 * gleam * 0.61;
        }
      }
      rg.putImageData(wave, 0, 0);
      out.globalCompositeOperation = "screen";
      out.globalAlpha = 0.9;
      out.drawImage(ribbon, 0, 727, W, 214);
      out.globalCompositeOperation = "source-over";
      out.globalAlpha = 1;
      out.fillStyle = falloff;
      out.fillRect(0, 682, W, 259);
      painted = true;
    }
    function tick(now) {
      raf = 0;
      if (!live || document.hidden) return;
      if (last && now - last < (page ? 95 : spin.moving ? 19 : small ? 32 : 31)) {
        raf = requestAnimationFrame(tick);
        return;
      }
      const dt = Math.min(100, now - (last || now)) * 1e-3;
      last = now;
      elapsed += dt;
      drag += (aim - drag) * Math.min(1, dt * 3.75);
      try {
        const start = performance.now();
        render(elapsed);
        if (small && !lightMode) {
          slow = Math.max(0, slow + (performance.now() - start > 24 ? 1 : -0.35));
          if (slow >= 7) {
            lightMode = true;
            globe = sculpture(true, true);
            resize();
          }
        }
      } catch {
        canvas.hidden = true;
        live = false;
        return;
      }
      raf = requestAnimationFrame(tick);
    }
    const play = () => {
      if (live && !document.hidden && !raf) {
        last = 0;
        raf = requestAnimationFrame(tick);
      }
    };
    const visibility = () => {
      if (document.hidden) {
        cancelAnimationFrame(raf);
        raf = 0;
      } else play();
    };
    document.addEventListener("visibilitychange", visibility);
    return {
      contact,
      grab(time) {
        if (live && !page) spin.start(time);
      },
      shift(dx, dy, x, y, time) {
        if (live && !page) spin.pull(dx, dy, x, y, time);
      },
      release(time, cancel) {
        spin.finish(time, cancel);
        leave();
      },
      set(n, i, running) {
        if (i >= 0 && (chosen !== i || n !== page)) {
          node = i;
          hit = elapsed;
        }
        chosen = i;
        page = n;
        live = running;
        if (!running || n) {
          spin.finish(performance.now(), true);
          leave();
        }
        if (!painted) render(elapsed);
        if (live) play();
        else {
          cancelAnimationFrame(raf);
          raf = 0;
        }
      },
      destroy() {
        live = false;
        cancelAnimationFrame(raf);
        ro?.disconnect();
        window.removeEventListener("resize", resize);
        host.removeEventListener("pointermove", move);
        host.removeEventListener("pointerleave", leave);
        host.removeEventListener("pointercancel", leave);
        window.removeEventListener("blur", leave);
        window.removeEventListener("scroll", leave);
        document.removeEventListener("visibilitychange", visibility);
      }
    };
  }

  // atlas/loom.js
  var paths = [
    [
      [0.06, 1.22, 0.2, 0.17, 0.07, 0.05],
      [0.41, 0.919, 0.16, 0.09, 0.12, 0.04],
      [0.68, 0.767, 0.04, 0.055, 0.139, -0.06],
      [0.81, 0.583, 0, -0.09, 0.126, -0.08],
      [0.688, 0.452, 0.08, -0.142, 0.135, 0.05],
      [0.608, 0.297, 0.18, -0.064, -0.036, 0.18],
      [0.76, 0.161, 0.21, 0.116, 0.136, 0.06],
      [0.985, 0.073, 0.08, 0.05, 0.292, -0.09],
      [1.29, -0.23, -0.2, -0.092, 0.23, 0.09]
    ],
    [
      [0.26, 1.28, 0.08, 0.18, 0.02, 0.11],
      [0.53, 0.838, 0.05, 0.14, 0.08, 0.19],
      [0.584, 0.437, -0.03, 0.097, 5e-3, 0.03],
      [0.785, 0.188, 0.08, -0.034, 0.168, -0.12],
      [0.935, 0.402, 0.15, -0.116, 0.08, 0.04],
      [0.79, 0.69, 0.1, -0.045, -0.139, 0.17],
      [0.576, 0.569, 0.04, 0.114, -0.083, 0.01],
      [0.694, 0.289, -0.07, 0.12, 0.117, -0.11],
      [1.27, 0.58, 0.05, -0.04, 0.29, 0.25]
    ],
    [
      [0.07, 0.885, 0.03, 0.04, 0.125, -0.04],
      [0.39, 0.687, 0.13, 0.03, 0.149, 0.14],
      [0.557, 0.495, 0.08, 0.075, 0.255, -0.06],
      [0.653, 0.315, -0.07, 0.053, 0.083, 0.12],
      [0.733, 0.474, 0.03, -0.16, 0.135, 0.08],
      [0.817, 0.675, 0.06, -0.1, 0.128, -0.07],
      [0.914, 0.538, 0.22, 0.097, 0.096, 0.04],
      [1, 0.28, 0.09, 0.13, 0.222, 0.11],
      [1.3, -0.12, 0.04, 0.19, 0.07, 0.05]
    ]
  ];
  function sample(knots, t) {
    let s = t * (knots.length - 1);
    const i = Math.min(knots.length - 2, Math.floor(s));
    s -= i;
    const a = knots[Math.max(0, i - 1)], b = knots[i], c = knots[i + 1], d = knots[Math.min(knots.length - 1, i + 2)];
    return b.map((v, j) => v + 0.5 * s * (c[j] - a[j] + s * (2 * a[j] - 5 * v + 4 * c[j] - d[j] + s * (-a[j] + 3 * v - 3 * c[j] + d[j]))));
  }
  var common = "#version 300 es\nprecision highp float;\n";
  var vertex = common + `
  layout(location=0) in vec3 i_uv;
  layout(location=1) in vec3 a;
  layout(location=2) in vec3 aw;
  layout(location=3) in vec3 b;
  layout(location=4) in vec3 bw;
  layout(location=5) in vec3 c;
  layout(location=6) in vec3 cw;
  uniform float time, layer, dpr;
  uniform vec3 weights, mouse, pulse;
  uniform vec2 scale, offset;
  out vec3 pos;
  out vec2 uv;
  out float light;

  void main() {
    float t = time * .54;
    bool dust = layer > 1.5;
    float u = i_uv.x;
    float v = i_uv.y * 2. - 1.;
    float seed = i_uv.z;
    vec3 p = a*weights.x + b*weights.y + c*weights.z;
    vec3 w = aw*weights.x + bw*weights.y + cw*weights.z;
    float g = dust ? 0. : layer;
    float f = u * 12. - t;
    p.x += .033*sin(f + v*.8) + .015*sin(u*21.+2.*t) + g*.028*sin(f+4.);
    p.y += .042*cos(1.26*f + v*.63) + .018*sin(24.*u-t*1.31) + g*.046*cos(.66*f);
    p.z += .055*cos(1.3*f + v);
    float tw = .65*sin(13.*u + t) + .43*sin(20.*u - t*.7) + g*.57;
    w.xy += vec2(sin(tw),cos(tw)-.9)*w.z*.62;
    w *= 1. + .16*sin(f+3.) + g*.33;
    float bow = (1.-v*v) * (.047 + .025*cos(f*1.82+v*2.3));
    float crease = .033*sin(5.3*v + 11.*u + sin(18.*u-v) + t)
                 + .016*sin(9.5*v + 13.*u + t*1.3)
                 + .004*sin(24.*v - 10.*u + .72*sin(f * 2.2));
    float fan = weights.z;
    p += w*v;
    p.xy += bow*vec2(sin(f+.5*v),cos(f*.7));
    p.xy += crease*vec2(sin(f+t*.74),cos(f+t*.74))*(.46+fan*.85);
    p.z += crease + .095*sin(v*2.9+u*18.+t) + .011*fan*cos(41.*v+7.*u);
    p.xy += .12 * (p.xy-vec2(.73,.5))*p.z;
    if (dust) {
      float r = .018 + seed*seed*.55;
      p.xy += r*vec2(sin(513.*seed+t*.46+u*4.),cos(211.*seed+t*.64+u*2.));
      p.y += .026*sin(seed*13.+u*6.-2.*t);
    }
    vec2 pt = (p.xy - vec2(.73,.5)) * scale + offset;
    vec2 delta = pt - mouse.xy;
    float force = exp(-dot(delta,delta)*21.)*mouse.z;
    pt += delta * force * (.41+.19*sin(v*4.+t));
    pt += (mouse.xy - vec2(.63,.5)) * vec2(.21,.24) * (p.z+.16) * mouse.z;
    float rad = length((pt-pulse.xy)*vec2(1.23,1.));
    float front = rad - pulse.z*.46;
    float ripple = sin(43.*front)*exp(-front*front*44.-pulse.z*1.35);
    pt += (pt-pulse.xy) * ripple*.32;
    p.z += .042*ripple + .05*force;
    pos = p;
    uv = i_uv.xy;
    light = dust ? (.14 + .86*pow(.5+.5*sin(seed*213.+t*2.3), 3.)) * (.9-seed*.51)
                 : 1. + force*.51 + abs(ripple)*1.6;
    gl_Position = vec4(pt.x*2.-1.,1.-pt.y*2.,0.,1.);
    gl_PointSize = (1.15+1.94*pow(seed,6.))*dpr;
  }
`;
  var fragment = common + `
  in vec3 pos;
  in vec2 uv;
  in float light;
  uniform float time, layer;
  uniform vec3 weights;
  out vec4 color;
  float hash(float n){return fract(sin(n*133.18)*4243.3);}
  void main(){
    float u=uv.x, v=uv.y;
    vec3 shade = vec3(1.,.47,.177)*weights.x + vec3(.23,.47,1.)*weights.y + vec3(1.,.132,.074)*weights.z;
    vec3 pearl = vec3(1.,.87,.69)*weights.x + vec3(.72,.96,1.)*weights.y + vec3(1.,.69,.46)*weights.z;
    if (layer>1.5) {
      float m = max(1.-length(gl_PointCoord-.5)*2.,0.);
      color = vec4(m*light*mix(shade,pearl,.57),1.);
      return;
    }
    vec3 norm = normalize(cross(dFdx(pos), dFdy(pos)));
    float t = time*.54;
    float edge = pow(1.-abs(norm.z),2.);
    float spec = abs(dot(norm,normalize(vec3(.34+.24*sin(t),.37,.89))));
    float rim = abs(dot(norm,normalize(vec3(-.63,.58,.46))));
    float face = pow(spec,9.)*.55 + pow(spec,75.)*1.34 + pow(rim,24.)*.9 + edge*1.3;
    float phase = 20.*u-2.1*t + 3.4*v + sin(6.*v + 1.2*t);
    float flow = pow(.5+.5*cos(phase),3.);
    float bands = .57+.43*sin(39.*v + sin(11.*v+u*7.+t)*2.6 + u*8.);
    // Subpixel anti-aliasing keeps the illuminated individual yarns apart.
    float lane = v * (148. + 50.*weights.z) + 1.5*sin(17.*v+5.*u-t*.28);
    float aa = smoothstep(.23,1.6,fwidth(lane));
    float thread = pow(.5+.5*cos(lane*6.283),5.);
    float noise = hash(floor(lane+.5));
    float filament = mix(.35+thread*(.61+2.2*noise*noise) + .41*noise, .89, aa);
    float dazzle = (1.-aa)*pow(noise,12.)*pow(.5+.5*cos(54.*u-4.*t+noise*19.),6.);
    float hem = exp(-min(v,1.-v)*240.);
    float fade = smoothstep(.0,.115,u)*(1.-smoothstep(.89,1.,u));
    float lum = (.071 + .28*face + .22*flow + .11*bands*bands + hem*.53 + dazzle*1.62);
    lum *= (.52 + .48*bands) * (.47+.53*flow) * (.82+.18*sin(88.*v+phase));
    lum *= filament * fade * light * (1.0-layer*.56);
    lum *= .44 + .56*smoothstep(0.,.055,min(v,1.-v));
    vec3 tint = mix(shade,pearl,clamp(.36*face + .35*flow + dazzle*.78,0.,1.));
    color = vec4(tint*lum*1.34,1.);
  }
`;
  var screenVertex = common + `
  out vec2 uv;
  void main() {
    uv = vec2((gl_VertexID<<1)&2, gl_VertexID&2);
    gl_Position = vec4(uv*2.-1.,0.,1.);
  }
`;
  var finish = common + `
  in vec2 uv;
  uniform sampler2D field;
  uniform vec3 weights;
  out vec4 color;
  void main(){
    vec3 silk = texture(field,uv).rgb;
    vec3 bloom = textureLod(field,uv,2.).rgb*.21 + textureLod(field,uv,4.).rgb*.23 + textureLod(field,uv,6.).rgb*.26;
    vec3 warmth = weights.x*vec3(.084,.046,.021) + weights.y*vec3(.012,.033,.086) + weights.z*vec3(.097,.016,.008);
    float g = fract(52.982*fract(.06711056*gl_FragCoord.x+.00583715*gl_FragCoord.y));
    vec3 ambient = vec3(.035,.033,.032) + warmth*exp(-4.*length(uv-vec2(.794,.53)));
    vec3 result = silk + bloom + ambient + (g-.5)*.026;
    color = vec4(result,1.);
  }
`;
  var dims = (width, height) => {
    const portrait = width <= 660 && height > width;
    return portrait ? [1.43, 0.69, 0.7, 0.318] : [Math.max(0.96, Math.min(1.08, 1.23 * height / width)), 1, 0.736, 0.49];
  };
  function program(gl, vert, frag) {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vert], [gl.FRAGMENT_SHADER, frag]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const uniforms = {};
    for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      const { name } = gl.getActiveUniform(p, i);
      uniforms[name] = gl.getUniformLocation(p, name);
    }
    return { p, uniforms };
  }
  function weave(gl) {
    const cloth = program(gl, vertex, fragment), screen = program(gl, screenVertex, finish);
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const across = 96, along = 212, specks = 2950;
    const size = (along + 1) * (across + 1);
    const vertices = new Float32Array((size + specks) * 21);
    let k = 0;
    function vertexData(u, v, seed2, knots) {
      vertices[k++] = u;
      vertices[k++] = v;
      vertices[k++] = seed2;
      vertices.set(knots, k);
      k += 18;
    }
    for (let i = 0; i <= along; i++) {
      const u = i / along;
      const knots = paths.flatMap((path) => sample(path, u));
      for (let j = 0; j <= across; j++) vertexData(u, j / across, 0, knots);
    }
    let seed = 1497;
    const rand = () => (seed = seed * 16807 % 2147483647) / 2147483647;
    for (let i = 0; i < specks; i++) {
      const u = rand();
      vertexData(u, rand(), rand(), paths.flatMap((path) => sample(path, u)));
    }
    const indices = new Uint16Array(along * across * 6);
    k = 0;
    for (let i = 0; i < along; i++) for (let j = 0; j < across; j++) {
      const s = i * (across + 1) + j, n = s + across + 1;
      indices.set([s, n, s + 1, s + 1, n, n + 1], k);
      k += 6;
    }
    const array = gl.createBuffer(), index = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, array);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    for (let i = 0; i < 7; i++) {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 84, i * 12);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, index);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    const field = gl.createTexture(), fbo = gl.createFramebuffer();
    gl.bindTexture(gl.TEXTURE_2D, field);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.blendFunc(gl.ONE, gl.ONE);
    return {
      resize(w, h) {
        gl.viewport(0, 0, w, h);
        gl.bindTexture(gl.TEXTURE_2D, field);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, field, 0);
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error("Framebuffer unavailable");
      },
      draw({ time, weights, mouse, pulse, frame, dpr }) {
        const un = cloth.uniforms;
        gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.enable(gl.BLEND);
        gl.useProgram(cloth.p);
        gl.bindVertexArray(vao);
        gl.uniform1f(un.time, time);
        gl.uniform1f(un.dpr, dpr);
        gl.uniform3fv(un.weights, weights);
        gl.uniform3fv(un.mouse, mouse);
        gl.uniform3fv(un.pulse, pulse);
        gl.uniform2f(un.scale, frame[0], frame[1]);
        gl.uniform2f(un.offset, frame[2], frame[3]);
        for (let i = 0; i < 2; i++) {
          gl.uniform1f(un.layer, i);
          gl.drawElements(gl.TRIANGLES, indices.length, gl.UNSIGNED_SHORT, 0);
        }
        gl.uniform1f(un.layer, 2);
        gl.drawArrays(gl.POINTS, size, specks);
        gl.bindVertexArray(null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.disable(gl.BLEND);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.useProgram(screen.p);
        gl.uniform3fv(screen.uniforms.weights, weights);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      },
      dispose() {
        gl.deleteTexture(field);
        gl.deleteFramebuffer(fbo);
        gl.deleteBuffer(array);
        gl.deleteBuffer(index);
        gl.deleteVertexArray(vao);
        gl.deleteProgram(cloth.p);
        gl.deleteProgram(screen.p);
      }
    };
  }
  function threadDrawing(ctx) {
    const samples = Array.from({ length: 105 }, (_, i) => paths.map((p) => sample(p, i / 104)));
    return {
      resize() {
      },
      dispose() {
      },
      draw({ time, weights, mouse, pulse, frame: [sx, sy, x0, y0], dpr }) {
        const { width, height } = ctx.canvas;
        ctx.globalCompositeOperation = "source-over";
        ctx.fillStyle = "#0b0a09";
        ctx.fillRect(0, 0, width, height);
        ctx.globalCompositeOperation = "lighter";
        const knots = samples.map((coords) => coords[0].map((_, j) => coords.reduce((s, row, i) => s + weights[i] * row[j], 0)));
        const base = [[251, 159, 79], [102, 187, 255], [255, 78, 40]];
        const rgb = base[0].map((_, i) => base.reduce((s, row, j) => s + weights[j] * row[i], 0));
        for (let i = 0; i < 360; i++) {
          const v = i / 180 - 1;
          const glint = 0.5 + 0.5 * Math.sin(v * 39 + Math.sin(12 * v + time) * 1.4);
          const hue = rgb.map((c) => Math.round(c + (248 - c) * glint * 0.53));
          ctx.lineWidth = (i % 9 ? 0.69 : 4.8) * dpr;
          ctx.strokeStyle = "rgba(" + hue.join(",") + "," + (0.08 + 0.42 * glint ** 3) * (i % 9 ? 1 : 0.43) + ")";
          ctx.beginPath();
          for (let j = 0; j < knots.length; j++) {
            const [x, y, z, a, b, c] = knots[j];
            const f = j * 0.116 - time * 0.54, w = 0.032 * Math.sin(j * 0.12 + v * 6 + time * 0.53) + 0.013 * Math.cos(v * 13 - j * 0.16);
            let px = (x - 0.73 + a * v + (0.046 + w) * Math.sin(f + v * 0.75) + c * 0.32 * Math.cos(f * 1.6) * v) * sx + x0;
            let py = (y - 0.5 + b * v + 0.046 * Math.cos(f * 1.26 + v * 0.7) + w * Math.cos(j * 0.18) + z * 0.1 * Math.cos(f * 2)) * sy + y0;
            const dist = (px - mouse[0]) ** 2 + (py - mouse[1]) ** 2;
            const f1 = mouse[2] * 0.44 * Math.exp(-23 * dist);
            const r = Math.hypot(px - pulse[0], py - pulse[1]) - pulse[2] * 0.46;
            const f2 = 0.28 * Math.sin(42 * r) * Math.exp(-r * r * 44 - pulse[2] * 1.35);
            px += (px - mouse[0]) * f1 + (px - pulse[0]) * f2;
            py += (py - mouse[1]) * f1 + (py - pulse[1]) * f2;
            ctx.lineTo(px * width, py * height);
          }
          ctx.stroke();
        }
      }
    };
  }
  function mountLoom(host, initial, paused, obscured) {
    const canvas = document.createElement("canvas");
    host.replaceChildren(canvas);
    let renderer;
    try {
      const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, depth: false, powerPreference: "low-power" });
      if (gl) renderer = weave(gl);
    } catch (error) {
      console.warn("Silk renderer unavailable", error);
    }
    let surface = canvas;
    if (!renderer) {
      surface = document.createElement("canvas");
      host.replaceChildren(surface);
      renderer = threadDrawing(surface.getContext("2d"));
    }
    const hero = host.closest(".room") || host.parentElement;
    const unit = (n) => [0, 1, 2].map((i) => Number(i === n));
    const state = { time: 0.32, weights: unit(initial), mouse: [0.69, 0.54, 0], pulse: [0, 0, 9] };
    let target = state.weights, from = target, mix2 = 1, visible = true, raf = 0, last = 0;
    const aim = [0.69, 0.54, 0];
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const awake = () => visible && !obscured && !document.hidden;
    function tick(now) {
      raf = 0;
      if (!awake()) return;
      const dt = last ? Math.min(0.075, (now - last) * 1e-3) : 0.016;
      last = now;
      if (!paused) {
        state.time += dt;
        state.pulse[2] += dt;
        for (let i = 0; i < 3; i++) state.mouse[i] += (aim[i] - state.mouse[i]) * (1 - Math.exp(-dt * 7.7));
      }
      if (mix2 < 1) {
        mix2 = Math.min(1, mix2 + dt / 1.14);
        const w = mix2 * mix2 * (3 - 2 * mix2);
        state.weights = from.map((value, i) => value + (target[i] - value) * w);
      }
      renderer.draw(state);
      if (!paused || mix2 < 1) raf = requestAnimationFrame(tick);
    }
    function sync() {
      cancelAnimationFrame(raf);
      last = 0;
      if (awake()) raf = requestAnimationFrame(tick);
    }
    function resize() {
      const w = host.clientWidth, h = host.clientHeight;
      if (!w || !h) return;
      const dpr = state.dpr = Math.min(window.devicePixelRatio || 1, 1.75, Math.sqrt(24e5 / (w * h)));
      state.frame = dims(w, h);
      surface.width = Math.round(w * dpr);
      surface.height = Math.round(h * dpr);
      renderer.resize(surface.width, surface.height);
      sync();
    }
    function point(e) {
      const box = surface.getBoundingClientRect();
      aim[0] = (e.clientX - box.left) / box.width;
      aim[1] = (e.clientY - box.top) / box.height;
      aim[2] = 1;
    }
    function pulse(e) {
      if (e.target.closest("button,a") || e.button !== 0 || paused) return;
      point(e);
      state.pulse = [aim[0], aim[1], 0];
    }
    function leave() {
      aim[2] = 0;
    }
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    const ro = new ResizeObserver(resize);
    resize();
    io.observe(host);
    ro.observe(host);
    const events = new AbortController(), opt = { signal: events.signal };
    document.addEventListener("visibilitychange", sync, opt);
    hero.addEventListener("pointermove", point, opt);
    hero.addEventListener("pointerdown", pulse, opt);
    hero.addEventListener("pointerleave", leave, opt);
    hero.addEventListener("pointercancel", leave, opt);
    surface.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      const fallback = document.createElement("canvas");
      host.replaceChildren(fallback);
      surface = fallback;
      renderer = threadDrawing(surface.getContext("2d"));
      resize();
    }, opt);
    return {
      update(n, stop, hidden) {
        paused = stop;
        obscured = hidden;
        if (target[n] !== 1) {
          from = state.weights.slice();
          target = unit(n);
          if (paused || reduced.matches) {
            state.weights = target;
            mix2 = 1;
          } else mix2 = 0;
        }
        if (paused && mix2 < 1) {
          state.weights = target;
          mix2 = 1;
        }
        sync();
      },
      destroy() {
        cancelAnimationFrame(raf);
        io.disconnect();
        ro.disconnect();
        events.abort();
        renderer.dispose();
        surface.remove();
        if (surface === canvas) canvas.getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext();
      }
    };
  }

  // atlas/planet.js
  function mountPlanet(orb) {
    let orbitFrame = 0, moving = false, turn2 = 0, grab = null, render;
    const ctx = orb.getContext("2d");
    function resize() {
      cancelAnimationFrame(orbitFrame);
      if (!orb.clientWidth || !orb.clientHeight) return;
      const w = orb.clientWidth, h = orb.clientHeight, ratio = Math.min(2, devicePixelRatio);
      orb.width = w * ratio;
      orb.height = h * ratio;
      ctx.scale(ratio, ratio);
      const mobile = w < 840;
      const r = Math.min(0.258 * w, 0.395 * h), cx = w * 0.5, cy = h * 0.5;
      const points = [];
      for (let i = 0; i < 6500; i++) {
        const v = 1 - (i + 0.5) / 3250;
        points.push([i * 2.39996323, Math.sqrt(1 - v * v), v]);
      }
      const sky = ctx.createRadialGradient(cx, cy, r * 0.58, cx, cy, r * 1.94);
      sky.addColorStop(0, "#101746");
      sky.addColorStop(0.247, "#3a51c956");
      sky.addColorStop(0.31, "#4344f448");
      sky.addColorStop(1, "#6031d000");
      const limb = ctx.createRadialGradient(0, 0, r * 0.58, 0, 0, r * 1.075);
      limb.addColorStop(0, "#03051bd0");
      limb.addColorStop(0.65, "#10145475");
      limb.addColorStop(0.846, "#324af685");
      limb.addColorStop(0.918, "#809dffad");
      limb.addColorStop(0.936, "#9fe3ffee");
      limb.addColorStop(0.95, "#5b91ff9c");
      limb.addColorStop(1, "#563dff00");
      const shade = ctx.createLinearGradient(-r, -r * 0.68, r, r * 0.7);
      shade.addColorStop(0.07, "#1d88fc5c");
      shade.addColorStop(0.53, "#070b2526");
      shade.addColorStop(0.93, "#281453aa");
      const flare = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
      flare.addColorStop(0, "white");
      flare.addColorStop(0.13, "#80ceff");
      flare.addColorStop(0.38, "#306dff80");
      flare.addColorStop(1, "#473cff00");
      function glow(x, y, width, height) {
        ctx.save();
        ctx.translate(x, y);
        ctx.scale(width, height);
        ctx.fillStyle = flare;
        ctx.fillRect(-1, -1, 2, 2);
        ctx.restore();
      }
      let last = -100;
      function frame(now) {
        if (moving) orbitFrame = requestAnimationFrame(frame);
        if (now - last < 38 && moving) return;
        if (moving && last > 0) turn2 += Math.min(90, now - last) * 19e-5;
        last = now;
        const t = turn2;
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = sky;
        ctx.fillRect(0, 0, w, h);
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(-0.3);
        ctx.beginPath();
        ctx.arc(0, 0, r * 1.08, 0, 2 * Math.PI);
        ctx.fillStyle = limb;
        ctx.fill();
        ctx.fillStyle = shade;
        ctx.fill();
        ctx.globalCompositeOperation = "lighter";
        const tint = ctx.createLinearGradient(-r, -r, r, r);
        tint.addColorStop(0, "#70faff");
        tint.addColorStop(0.42, "#5688ff");
        tint.addColorStop(0.8, "#ac76ff");
        tint.addColorStop(1, "#ffbdec");
        ctx.fillStyle = tint;
        for (const [angle, latitude, v] of points) {
          const a = angle + t, z = Math.cos(a) * latitude;
          const fold = Math.sin(16 * v + a * 3) * Math.cos(7 * v - a * 2);
          const radius = r * (1 + 0.017 * fold) / (1.016 - z * 0.18);
          const size = (1.33 + 0.75 * z) * (1 + 0.55 * fold) * (mobile ? 0.66 : 1);
          ctx.globalAlpha = Math.min(1, (z < 0 ? 0.24 : 0.86) - 0.24 * fold);
          ctx.fillRect(radius * latitude * Math.sin(a), radius * v, size, size);
        }
        ctx.globalAlpha = 0.82;
        ctx.save();
        ctx.rotate(-0.63);
        glow(0, -r * 1.042, r * 0.45, r * 0.2);
        glow(0, -r * 1.042, r * 0.57, r * 0.021);
        ctx.restore();
        ctx.lineWidth = 0.8;
        ctx.strokeStyle = tint;
        ctx.globalAlpha = 0.75;
        ctx.shadowBlur = 9;
        ctx.shadowColor = "#80a7ff";
        ctx.beginPath();
        ctx.ellipse(0, 0, r * 1.66, r * 0.267, 0, -0.89, Math.PI + 0.89);
        ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.globalAlpha = 0.37;
        ctx.beginPath();
        ctx.ellipse(0, 0, r * 1.79, r * 0.3, 0, -0.934, Math.PI + 0.934);
        ctx.stroke();
        ctx.globalAlpha = 0.98;
        for (let j = 0; j < 3; j++) {
          const angle = 2 * t + 2.094 * j;
          const x = r * 1.66 * Math.cos(angle), y = r * 0.267 * Math.sin(angle);
          if (y < 0 && Math.abs(x) < r * 1.04) continue;
          glow(x, y, r * 0.102, r * 0.074);
          glow(x, y, r * 0.22, r * 9e-3);
        }
        for (let i = 0; i < 1700; i++) {
          const a = i * 2.399963 + t, far = Math.sin(a) < 0;
          const x = r * (1.65 + 0.1 * Math.sin(i * 26)) * Math.cos(a);
          if (far && Math.abs(x) < r * 0.95) continue;
          ctx.globalAlpha = 0.26 + 0.22 * Math.cos(a * 3) + (i % 11 ? 0.19 : 0.5);
          ctx.fillRect(x, Math.sin(a) * r * (0.265 + 0.038 * Math.cos(i * 18)), i % 9 ? 1.5 : 3.5, mobile ? 0.8 : 1.4);
        }
        ctx.restore();
      }
      render = frame;
      frame(performance.now());
    }
    function down(e) {
      grab = [e.pointerId, e.clientX, turn2];
      orb.setPointerCapture(e.pointerId);
    }
    function move(e) {
      if (!grab || grab[0] !== e.pointerId) return;
      turn2 = grab[2] + (e.clientX - grab[1]) / Math.max(120, orb.clientWidth) * 5;
      if (!moving) render?.(performance.now());
    }
    function up() {
      grab = null;
    }
    const events = { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up, lostpointercapture: up };
    for (const k in events) orb.addEventListener(k, events[k]);
    const ro = new ResizeObserver(resize);
    ro.observe(orb);
    resize();
    return {
      set(on) {
        if (moving === on) return;
        moving = on;
        cancelAnimationFrame(orbitFrame);
        render?.(performance.now());
      },
      destroy() {
        cancelAnimationFrame(orbitFrame);
        ro.disconnect();
        for (const k in events) orb.removeEventListener(k, events[k]);
      }
    };
  }

  // atlas/prism.js
  function softLight(g, x, y, rx, ry, rgb, opacity) {
    g.save();
    g.translate(x, y);
    g.scale(rx, ry);
    const light = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (const [a, v] of [[0, 1], [0.21, 0.78], [0.54, 0.29], [1, 0]]) light.addColorStop(a, "rgba(" + rgb + "," + v + ")");
    g.globalAlpha *= opacity;
    g.fillStyle = light;
    g.fillRect(-1, -1, 2, 2);
    g.restore();
  }
  function silk(g, path, gradient, weight, power) {
    g.save();
    g.lineCap = "round";
    g.lineJoin = "round";
    g.strokeStyle = gradient;
    const alpha = g.globalAlpha * power;
    for (const [width, gain] of [[13, 0.068], [6, 0.165], [2.35, 0.35], [0.94, 0.91]]) {
      g.globalAlpha = alpha * gain;
      g.lineWidth = width * weight;
      g.stroke(path);
    }
    g.restore();
  }
  function opal(g, x1, y1, x2, y2, reverse = false) {
    const light = g.createLinearGradient(x1, y1, x2, y2);
    const bands = [[0, "#ff792600"], [0.17, "#ff7221c9"], [0.32, "#ffdb7d"], [0.45, "#ff91b2"], [0.63, "#e56aff"], [0.78, "#8e80ff"], [0.9, "#76dbffbf"], [1, "#96faff00"]];
    for (const [p, c] of bands) light.addColorStop(reverse ? 1 - p : p, c);
    return light;
  }
  function drawRipple(g, age, seed) {
    if (age < 0 || age > 0.87) return;
    const p = age / 0.87, k = 1 - (1 - p) ** 3;
    const alpha = (1 - p) ** 1.36 * Math.min(1, p * 20);
    g.save();
    g.globalAlpha = alpha;
    g.rotate(-0.67 + seed * 0.72 + k * 0.86);
    const r = 12 + 98 * k;
    const wash = g.createRadialGradient(0, 0, 0, 0, 0, r + 10);
    for (const [q, c] of [[0, "#ffb16000"], [0.54, "#ff6a3b0a"], [0.72, "#ff73861a"], [0.86, "#e548ff53"], [0.91, "#836eff68"], [0.95, "#5acbff3c"], [1, "#9ce1ff00"]]) wash.addColorStop(q, c);
    g.fillStyle = wash;
    g.fillRect(-r - 10, -r - 10, 2 * r + 20, 2 * r + 20);
    for (let i = 0; i < 3; i++) {
      g.save();
      g.rotate(i * 1.85 - 0.45 * k * i);
      const a = r * (1 - i * 0.066), b = a * (1 - i * 0.049);
      const glass = opal(g, -a, 0, a, 0, i === 1);
      const curve = new Path2D();
      curve.ellipse(0, 0, a, b, 0, i ? -0.18 : 0, i ? Math.PI + 0.14 : Math.PI * 2);
      silk(g, curve, glass, i ? 1.18 : 1.7, i ? 0.77 : 1);
      softLight(g, 0, b, 29, 8, i === 1 ? "255,155,39" : "205,94,255", 0.55);
      g.restore();
    }
    g.restore();
  }
  function drawPointer(g, points, t, power, scale = 1) {
    if (!points.length || power < 5e-3) return;
    const head = points[0], end = points[points.length - 1];
    const span = Math.hypot(end.x - head.x, end.y - head.y);
    g.save();
    g.globalAlpha = power;
    g.globalCompositeOperation = "lighter";
    if (span > 2) {
      const strength = Math.min(1, span / 57);
      const ribbon = g.createLinearGradient(end.x, end.y, head.x, head.y);
      for (const [p, c2] of [[0, "#5f52ff00"], [0.17, "#7060ff68"], [0.32, "#926bffd9"], [0.55, "#f259ed"], [0.72, "#ff8068"], [0.91, "#ffd782"], [1, "#fffcda"]]) ribbon.addColorStop(p, c2);
      for (let k = -1; k <= 1; k++) {
        const strip = new Path2D();
        strip.moveTo(head.x, head.y);
        let last = head;
        for (let i = 1; i < points.length; i++) {
          const a = points[i - 1], b = points[i], c2 = points[i + 1] || b, u = i / (points.length - 1);
          const vx = c2.x - a.x, vy = c2.y - a.y, len = Math.max(0.1, Math.hypot(vx, vy));
          const offset = strength * scale * Math.sin(Math.PI * u) * (k * 8 * Math.cos(6 * u - 3.1 * t) + 4 * Math.sin(7 * u - 4 * t));
          const x = b.x - vy / len * offset, y = b.y + vx / len * offset;
          strip.quadraticCurveTo(last.x, last.y, (last.x + x) * 0.5, (last.y + y) * 0.5);
          last = { x, y };
        }
        strip.lineTo(end.x, end.y);
        silk(g, strip, ribbon, (k ? 0.79 : 1.5) * scale, (k ? 0.63 : 0.96) * strength);
      }
    }
    g.translate(head.x, head.y);
    g.scale(scale, scale);
    const s = Math.sin(t * 2.28), c = Math.cos(t * 1.86);
    g.rotate(-0.48 + 0.32 * s);
    softLight(g, -16, 3, 53, 30, "255,102,29", 0.315);
    softLight(g, 18, -6, 56, 35, "161,65,255", 0.42);
    softLight(g, 23, -8, 32, 16, "90,188,255", 0.24);
    const gradient = opal(g, -48, 0, 48, 0);
    for (let i = 0; i < 2; i++) {
      const v = i ? 1 : -1, r = new Path2D();
      r.moveTo(-48, 4 * c);
      r.bezierCurveTo(-23, v * (21 + 5 * c), -15, v * (18 + 8 * s), 5, 0.4 * v + 4 * s);
      r.bezierCurveTo(23, v * (-17 - 7 * s), 35, -v * (10 + 4 * c), 48, -5 * c);
      silk(g, r, gradient, i ? 1.04 : 0.75, i ? 0.78 : 0.6);
    }
    softLight(g, 0, 0, 10, 6, "255,234,207", 0.62);
    g.restore();
  }
  function prismHover(host, board) {
    const g = host.getContext("2d");
    if (!g) return;
    let points = [], shown = 0, goal = 0, frame = 0, previous = 0, scale = 1;
    const pointer = { x: 0, y: 0 };
    function reset() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      previous = 0;
      points = [];
      shown = goal = 0;
      host.hidden = true;
    }
    function fade() {
      goal = 0;
    }
    function tick(now) {
      frame = 0;
      const dt = previous ? Math.min(0.06, Math.max(1e-3, (now - previous) / 1e3)) : 0.016;
      previous = now;
      shown += (goal - shown) * (1 - Math.exp(-dt * (goal ? 19 : 12)));
      if (!goal && shown < 9e-3) {
        reset();
        return;
      }
      const steps = Math.ceil(dt * 125), mix2 = 1 - Math.exp(-dt * 74 / steps);
      const half = 288 * scale;
      for (let n = 0; n < steps; n++) {
        for (let i = 1; i < points.length; i++) {
          const q = points[i], lead = points[i - 1];
          q.x += (lead.x - q.x) * mix2;
          q.y += (lead.y - q.y) * mix2;
          const dx = q.x - pointer.x, dy = q.y - pointer.y, d = Math.hypot(dx, dy);
          if (d > half * 0.86) {
            q.x = pointer.x + dx * half * 0.86 / d;
            q.y = pointer.y + dy * half * 0.86 / d;
          }
        }
      }
      const left = pointer.x - half, top = pointer.y - half;
      host.style.transform = "translate3d(" + left + "px," + top + "px,0)";
      const density = host.width / (2 * half);
      g.setTransform(density, 0, 0, density, 0, 0);
      g.clearRect(0, 0, 2 * half, 2 * half);
      g.translate(-left, -top);
      drawPointer(g, points, now * 1e-3, shown, scale);
      frame = requestAnimationFrame(tick);
    }
    function follow(e) {
      if (e.pointerType === "touch" || e.isPrimary === false && e.pointerType !== "mouse") {
        fade();
        return;
      }
      const reading = e.target.closest?.(".reading"), text = e.target.closest?.(".chapter,.topTools,.counts,nav,button:not(.launch)");
      goal = reading ? 0.37 : text ? 0.67 : 1;
      const box = board.getBoundingClientRect();
      pointer.x = e.clientX - box.left;
      pointer.y = e.clientY - box.top;
      if (!points.length) {
        scale = Math.max(0.77, Math.min(1.24, window.innerWidth / 1350));
        const size = 576 * scale;
        host.width = host.height = Math.ceil(size * Math.min(1.5, window.devicePixelRatio || 1));
        host.style.width = host.style.height = size + "px";
        host.hidden = false;
        points = [pointer, ...Array.from({ length: 19 }, () => ({ ...pointer }))];
      }
      if (!frame) frame = requestAnimationFrame(tick);
    }
    function touch(e) {
      if (e.pointerType === "touch") reset();
    }
    function mute() {
      if (goal) goal = 0.29;
    }
    const bind = [
      [board, "pointermove", follow],
      [board, "pointerenter", follow],
      [board, "pointerleave", fade],
      [board, "pointercancel", fade],
      [board, "pointerdown", touch],
      [board, "click", mute],
      [window, "blur", reset],
      [window, "resize", reset],
      [document, "visibilitychange", reset],
      [document, "scroll", reset]
    ];
    for (const [node, event, fn] of bind) node.addEventListener(event, fn, { capture: true, passive: true });
    return () => {
      for (const [node, event, fn] of bind) node.removeEventListener(event, fn, true);
      reset();
    };
  }

  // atlas/gold.js
  var lifetime = 1.16;
  var sat = (x) => Math.max(0, Math.min(1, x));
  function radiance(g, x, y, rx, ry, alpha) {
    if (alpha <= 0) return;
    g.save();
    g.translate(x, y);
    g.scale(rx, ry);
    const light = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    light.addColorStop(0, "#fffbe1");
    light.addColorStop(0.13, "#ffce63e6");
    light.addColorStop(0.38, "#ffab1988");
    light.addColorStop(0.7, "#ff850e27");
    light.addColorStop(1, "#ff840000");
    g.globalAlpha = alpha;
    g.fillStyle = light;
    g.fillRect(-1, -1, 2, 2);
    g.restore();
  }
  function star(g, x, y, r, alpha, angle) {
    radiance(g, x, y, r * 1.9, r * 1.9, alpha * 0.74);
    g.save();
    g.translate(x, y);
    g.rotate(angle);
    g.globalAlpha = alpha;
    g.fillStyle = "#ffe799";
    g.beginPath();
    g.moveTo(-r, 0);
    g.bezierCurveTo(-r * 0.13, -r * 0.085, -r * 0.1, -r * 0.14, 0, -r * 1.55);
    g.bezierCurveTo(r * 0.1, -r * 0.14, r * 0.13, -r * 0.085, r, 0);
    g.bezierCurveTo(r * 0.13, r * 0.085, r * 0.1, r * 0.14, 0, r * 1.55);
    g.bezierCurveTo(-r * 0.1, r * 0.14, -r * 0.13, r * 0.085, -r, 0);
    g.fill();
    g.restore();
  }
  function drawGold(g, x, y, age, scale = 1, seed = 0) {
    if (age < 0 || age >= lifetime) return;
    g.save();
    g.translate(x, y);
    g.scale(scale, scale);
    g.globalCompositeOperation = "lighter";
    drawRipple(g, age, seed);
    const hot = Math.exp(-age * 6.1), bloom = Math.exp(-age * 3.8);
    radiance(g, 0, 0, 96, 84, 0.87 * bloom);
    radiance(g, 0, 0, 180, 6, 0.95 * hot);
    radiance(g, 0, 0, 40, 31, hot * 0.89);
    star(g, 0, 0, 24, hot, 0.14);
    for (let i = 0; i < 22; i++) {
      const h = i + seed * 1.371;
      const fan = i < 15;
      const t = age - 0.018 * (i % 5);
      if (t <= 0) continue;
      const p = t / (0.74 + 0.32 * (0.5 + 0.5 * Math.sin(28.85 * h)));
      if (p > 1) continue;
      const a = fan ? (i * 7 % 15 - 7) * 0.207 + 0.095 * Math.cos(h * 7.7) : 1.81 + (i - 15) * 0.446 + 0.12 * Math.sin(h);
      const dist = (fan ? 105 : 56) + (fan ? 38 : 22) * Math.sin(3.92 * h + 0.4);
      const dx = Math.sin(a) * dist, dy = -Math.cos(a) * dist;
      const curl = 17 * Math.sin(h * 2.181);
      const fall = 31 + 16 * Math.cos(h * 4.77);
      const at = (u) => {
        const d = 1 - Math.exp(-u * 4.45);
        return [dx * d + curl * u * u, dy * d - 46 * u + fall * u * u];
      };
      const [ex, ey] = at(t), [sx, sy] = at(Math.max(0, t - 0.142)), [mx, my] = at(Math.max(0, t - 0.071));
      const light = sat(t * 24) * sat((1 - p) * 1.75) * (fan ? 1 : 0.76);
      const thickness = 0.74 + 0.57 * (1 + Math.cos(h * 7.9));
      if (t < 0.76) {
        const ray2 = g.createLinearGradient(sx, sy, ex, ey);
        ray2.addColorStop(0, "#ff991000");
        ray2.addColorStop(0.57, "#ffb118ad");
        ray2.addColorStop(1, "#fff4ae");
        g.beginPath();
        g.moveTo(sx, sy);
        g.quadraticCurveTo(2 * mx - (ex + sx) * 0.5, 2 * my - (ey + sy) * 0.5, ex, ey);
        g.strokeStyle = ray2;
        g.lineCap = "round";
        g.globalAlpha = light * (1 - t / 0.76) * 0.185;
        g.lineWidth = 4.6 * thickness;
        g.stroke();
        g.globalAlpha *= 5.3;
        g.lineWidth = thickness;
        g.stroke();
      }
      const r = (i % 3 === 0 ? 7.85 : 3.77) * (0.75 + 0.25 * Math.cos(h * 3.9 + t * 13));
      star(g, ex, ey, r, light, 0.28 * Math.cos(h) + 0.55 * t);
    }
    g.restore();
  }
  function goldClicks(host) {
    const bursts = [];
    let frame = 0, serial = 0;
    function clear() {
      cancelAnimationFrame(frame);
      frame = 0;
      while (bursts.length) bursts.pop().canvas.remove();
    }
    function paint(now) {
      frame = 0;
      for (let i = bursts.length - 1; i >= 0; i--) {
        const { canvas, g, start, seed } = bursts[i], t = Math.max(0, now - start) * 1e-3;
        if (t >= lifetime) {
          canvas.remove();
          bursts.splice(i, 1);
          continue;
        }
        g.clearRect(0, 0, 400, 320);
        drawGold(g, 200, 191, t, 1, seed);
      }
      if (bursts.length) frame = requestAnimationFrame(paint);
    }
    function fire(e) {
      if (e.button !== 0 || e.target.closest?.(".utilities") || !e.detail && e.clientX === 0 && e.clientY === 0) return;
      const scale = Math.max(0.68, Math.min(1.17, window.innerWidth / 1360));
      const density = scale * Math.min(2, window.devicePixelRatio || 1);
      const canvas = document.createElement("canvas");
      const g = canvas.getContext("2d");
      if (!g) return;
      canvas.width = Math.ceil(400 * density);
      canvas.height = Math.ceil(320 * density);
      g.scale(canvas.width / 400, canvas.height / 320);
      canvas.style.width = 400 * scale + "px";
      canvas.style.height = 320 * scale + "px";
      const bounds = host.getBoundingClientRect();
      canvas.style.left = e.clientX - bounds.left - 200 * scale + "px";
      canvas.style.top = e.clientY - bounds.top - 191 * scale + "px";
      if (bursts.length === 3) bursts.shift().canvas.remove();
      host.appendChild(canvas);
      const start = performance.now();
      bursts.push({ canvas, g, start, seed: serial++ });
      drawGold(g, 200, 191, 0, 1, serial - 1);
      if (!frame) frame = requestAnimationFrame(paint);
    }
    host.parentElement.addEventListener("click", fire, true);
    document.addEventListener("visibilitychange", clear);
    window.addEventListener("resize", clear);
    return () => {
      host.parentElement?.removeEventListener("click", fire, true);
      document.removeEventListener("visibilitychange", clear);
      window.removeEventListener("resize", clear);
      clear();
    };
  }

  // optics.js
  var curves = define_remotionFrames_default;
  var tau = 2 * Math.PI;
  var { cos: cos2, sin: sin2 } = Math;
  var ice = "#64deff";
  var gold = "#ffc169";
  var mint = "#63ffde";
  var clamp2 = (x) => Math.max(0, Math.min(1, x));
  var fx = (name, t) => {
    const samples = curves[name], n = Math.max(0, Math.min(samples.length - 1, t * 60)), a = Math.floor(n);
    return samples[a] + (samples[Math.ceil(n)] - samples[a]) * (n - a);
  };
  var blend = (a, b, f) => a + (b - a) * f;
  function interlace(p) {
    return (q) => {
      const f = clamp2(q) * (p.length - 1), i = Math.min(p.length - 2, f | 0);
      return [blend(p[i][0], p[i + 1][0], f - i), blend(p[i][1], p[i + 1][1], f - i)];
    };
  }
  function lensBox(img) {
    if (!img || !img.naturalWidth) return null;
    const r = img.getBoundingClientRect(), s = getComputedStyle(img), aspect = img.naturalWidth / img.naturalHeight;
    if (!r.width || !r.height) return null;
    const w = s.objectFit === "fill" ? r.width : (s.objectFit === "contain" ? Math.min : Math.max)(r.width, r.height * aspect);
    const h = s.objectFit === "fill" ? r.height : w / aspect;
    const [x, y] = s.objectPosition.split(" ").map((t) => parseFloat(t) / 100);
    const x0 = r.x + (r.width - w) * x, y0 = r.y + (r.height - h) * y;
    return { w, h, xy: (a, b) => [x0 + w * a, y0 + h * b] };
  }
  function brush(c, u) {
    function light(x, y, size, col, k, stretch = 1, rot = 0) {
      if (k < 5e-3 || size <= 0) return;
      c.save();
      c.translate(x, y);
      c.rotate(rot);
      c.scale(size * stretch, size);
      const f = c.createRadialGradient(0, 0, 0, 0, 0, 1);
      f.addColorStop(0, col);
      f.addColorStop(0.29, col + "65");
      f.addColorStop(1, col + "00");
      c.globalAlpha = clamp2(k);
      c.fillStyle = f;
      c.fillRect(-1, -1, 2, 2);
      c.restore();
    }
    function glint(x, y, r, col, k) {
      if (k < 5e-3) return;
      light(x, y, 5 * r, col, k * 0.44);
      light(x, y, 1.55 * r, col, k * 0.66, 2.7);
      light(x, y, 0.33 * r, col, k, 15);
      light(x, y, 0.17 * r, "#fffbe0", k, 5, Math.PI / 2);
      light(x, y, 0.62 * r, "#ffffff", k);
    }
    function trace(p, start, end, col, k, width = 1, count = 32) {
      if (k < 5e-3 || start === end) return;
      c.beginPath();
      c.moveTo(...p(start));
      for (let i = 1; i <= count; i++) c.lineTo(...p(blend(start, end, i / count)));
      c.strokeStyle = col;
      c.globalAlpha = clamp2(k);
      c.lineWidth = Math.max(0.5, u * width);
      c.stroke();
    }
    function beam(p, f, col, k = 1, d = 0.19) {
      f = clamp2(f);
      const strength = k * clamp2((1 - f) * 14);
      trace(p, Math.max(0, f - d), f, col, strength * 0.14, 6, 15);
      trace(p, Math.max(0, f - d * 0.8), f, col, strength * 0.59, 1.7, 15);
      trace(p, Math.max(0, f - d * 0.31), f, "#ffffff", strength * 0.9, 1, 9);
      glint(...p(f), u * 5, col, strength);
    }
    function fan(x, y, angle, open, len, col, power) {
      c.save();
      c.translate(x, y);
      c.rotate(angle);
      const grad = c.createLinearGradient(0, 0, len, 0);
      grad.addColorStop(0, col);
      grad.addColorStop(0.26, col + "64");
      grad.addColorStop(1, col + "00");
      c.beginPath();
      c.moveTo(0, 0);
      c.lineTo(len, len * open);
      c.lineTo(len, -len * open);
      c.closePath();
      c.fillStyle = grad;
      c.globalAlpha = clamp2(power);
      c.fill();
      c.restore();
    }
    function clockwork(x, y, rx, ry, t, tilt, col, k = 1, count = 60) {
      const ca = cos2(tilt), sa = sin2(tilt);
      const pos = (a, d = 1) => [x + d * (cos2(a) * rx * ca - sin2(a) * ry * sa), y + d * (cos2(a) * rx * sa + sin2(a) * ry * ca)];
      for (let j = 0; j < count; j++) {
        const a = tau * j / count + t, major = !(j % 5);
        c.beginPath();
        c.moveTo(...pos(a));
        c.lineTo(...pos(a, major ? 1.063 : 1.022));
        c.lineWidth = (major ? 1.6 : 0.88) * u;
        c.globalAlpha = k * (major ? 0.64 : 0.4);
        c.strokeStyle = col;
        c.stroke();
      }
    }
    return { light, glint, trace, beam, fan, clockwork };
  }
  function prismMap(c, r, t, scale, back) {
    if (!r || r.bottom < 0 || r.y > innerHeight || r.width < 1) return;
    const { glint, light, trace, beam, fan, clockwork } = brush(c, scale);
    const x = r.left + r.width * 0.5, y = r.top + r.height * 0.574;
    const s = back ? 1 : fx("resolve", t), power = back ? 0 : fx("pulse", t - 0.19);
    const R = r.width * (0.456 + 0.115 * (1 - s));
    c.save();
    c.globalCompositeOperation = "lighter";
    light(x, y, R * 0.77, ice, 0.13 + 0.2 * power, 1.6);
    for (let j = 0; j < 3; j++) {
      const col = j === 1 ? ice : gold, rot = -0.215 + j * 0.141;
      const ring = (a) => [x + R * (1 + j * 0.077) * cos2(a * tau), y + R * (0.247 + j * 0.045) * sin2(a * tau) + rot * R * cos2(tau * a)];
      const turn2 = (j * 0.371 + t * (0.044 + j * 9e-3)) % 1;
      trace(ring, 0, 1, col, 0.23 + 0.1 * power, 1.2, 90);
      beam(ring, turn2, col, 0.96, 0.155);
    }
    clockwork(x, y, R * 1.13, R * 0.302, t * 0.089, -0.067, gold, 0.83, 90);
    if (power > 0) for (let j = 0; j < 21; j++) fan(x, y, -Math.PI * 0.9 + j * 0.12, 0.012, R * (0.55 + j % 6 * 0.13), j % 3 ? gold : ice, power * 0.33);
    glint(x, y + R * 0.25, 7 * scale, gold, 0.7 + 0.23 * sin2(t * 1.3));
    c.restore();
  }
  function prismChapter(c, j, w, h, t, u, img) {
    const { glint, light, trace, beam, fan, clockwork } = brush(c, u);
    const pulse = fx("pulse", t - 0.16), f = fx("aperture", t), s = fx("resolve", t - 0.02);
    const R = Math.min(w, h);
    c.save();
    c.globalCompositeOperation = "lighter";
    c.lineCap = "round";
    const xy = img?.xy || ((x, y) => [x * w, y * h]);
    if (j === 0) {
      const [x, y] = xy(0.849, 0.696);
      for (let k = 0; k < 19; k++) {
        const p = (q) => [x - (x + 0.1 * w) * q, y - h * (0.86 * q * (1 - q) * (0.35 + 0.046 * k) + 0.087 * q * sin2(8 * q + k * 0.076 + t * 0.42) - q * 0.185)];
        const col = k % 5 === 0 ? ice : gold;
        trace(p, 0, f, col, k % 5 === 0 ? 0.34 : 0.13, 1, 58);
        if (!(k % 4)) beam(p, (0.13 * t + 0.14 * k) % 1, col, 0.91, 0.107);
      }
      const v = Math.sin(0.65 * t);
      fan(x, y, -2.14 + v * 0.072, 0.265, R * 0.77, gold, 0.23 + 0.34 * pulse);
      for (let i = 0; i < 55; i++) {
        const p = (i * 0.382 + t * 0.154) % 1;
        light(x - R * p * (0.18 + 0.57 * (0.5 + 0.5 * sin2(i * 313.3))), y - R * p * 0.56, 1.1 + 3 * (i % 5) / 5, gold, 0.82 * sin2(p * Math.PI));
      }
      glint(x, y, 15 * u, gold, 0.68 + 0.32 * pulse);
    }
    if (j === 1) {
      const [x, y] = xy(0.892, 0.088), [cx, cy] = xy(0.82, 0.883);
      const globe = (q) => [cx + imgW * (0.482 + 3e-3 * sin2(t * 0.71)) * cos2(Math.PI * (0.946 + 0.694 * q)), cy + imgH * 0.801 * sin2(Math.PI * (0.946 + 0.694 * q))];
      const imgW = img?.w || w, imgH = img?.h || h;
      trace(globe, 0, f, ice, 0.15, 10, 100);
      trace(globe, 0, f, ice, 0.45, 1.3, 100);
      beam(globe, (0.083 * t + 0.15) % 1, ice, 0.96);
      glint(x, y, 18 * u, gold, 0.93);
      light(x, y, 36 * u, gold, 0.23 + 0.22 * pulse, 3);
      const bases = [[0.558, 0.539], [0.708, 0.342], [0.602, 0.427], [0.486, 0.674], [0.761, 0.246], [0.569, 0.351]];
      for (let k = 0; k < 9; k++) {
        const start = bases[k % bases.length], end = k < 6 ? [1.04, 0.05 + 0.103 * k] : bases[k - 5];
        const p = (v) => xy(blend(start[0], end[0], v), blend(start[1], end[1], v) - 4 * v * (1 - v) * (k < 6 ? 0.15 + k * 0.031 : 0.072));
        const col = k % 2 ? gold : ice;
        trace(p, 0, fx("glide", t - k * 0.062), col, 0.31, 1.12);
        beam(p, (t * (0.127 + 0.022 * k) + 0.318 * k) % 1, col, 0.98, 0.17);
        glint(...p(0), 4.25 * u, col, 0.62 + 0.29 * cos2(t * 2 + k));
      }
    }
    if (j === 2) {
      const x = 0.5 * w, y = 0.515 * h, d = fx("scatter", t - 0.07);
      for (let k = 0; k < 3; k++) {
        const v = fx("scatter", t - k * 0.12), rx = w * (0.17 + v * 0.56);
        const trail2 = (a) => [x + cos2(a * tau) * rx, y + sin2(a * tau) * h * (0.055 + 0.57 * v)];
        trace(trail2, 0, 1, k === 1 ? gold : ice, (1 - v) * 0.58, 3.1, 138);
      }
      for (let k = 0; k < 37; k++) {
        const a = k * 2.39996 + t * 0.014;
        const p = (b) => [x + w * b * 0.66 * cos2(a), y + h * b * 0.69 * sin2(a)];
        trace(p, 0.38 + 0.13 * d, 0.4 + d * (0.46 + k % 8 * 0.033), k % 3 ? "#b393ff" : gold, 0.054 + 0.46 * pulse, k % 4 === 0 ? 2 : 0.65, 2);
      }
      glint(x, y, 25 * u, gold, 0.55 * pulse);
    }
    if (j === 3) {
      const [x, y] = xy(0.64, 0.182), portrait = w < h;
      const cx = w * (portrait ? 0.51 : 0.778), cy = h * (portrait ? 0.658 : 0.409), r = portrait ? Math.min(w * 0.42, h * 0.198) : Math.min(w * 0.197, h * 0.37);
      light(x, y, 6 * u, gold, 0.32 + pulse * 0.14, 5, -0.41);
      light(cx, cy + r * 0.78, r * 0.15, gold, 0.22 + 0.18 * pulse, 4.5);
      clockwork(cx, cy, r * 1.12, r * 1.02, t * 0.037, 0, gold, 0.84, 80);
      for (let k = 0; k < 8; k++) {
        const a = tau * (k / 8 + 0.0625) + 0.08 * sin2(t * 0.72);
        const q = fx("aperture", t - 1.05 - k * 0.178);
        if (q === 1) continue;
        const line = (p) => [cx + r * cos2(a) * (1 - 0.77 * p), cy + r * 0.91 * sin2(a) * (1 - 0.77 * p)];
        trace(line, 0.12, 0.9, ice, (1 - q) * 0.24, 1.4);
        if (q > 0) beam(line, q, gold, 1, 0.27);
      }
    }
    if (j === 4) {
      const rx = w * 0.426, ry = h * 0.37, x = w / 2, y = h * 0.495;
      clockwork(x, y, rx * (1.018 + (1 - s) * 0.18), ry * (1.018 + (1 - s) * 0.18), -0.21 * t, 0, mint, 0.79, 120);
      for (let k = 0; k < 12; k++) {
        const a = tau * (k + 0.5) / 12, v = (t * 0.21 - k / 12 + 1) % 1;
        const p = (q) => [x + rx * q * cos2(a), y + ry * q * sin2(a)];
        trace(p, 0.82, 1.06, k % 2 ? ice : mint, 0.12 + 0.48 * (1 - v) ** 8, 1.25);
        glint(...p(0.84), 6 * u, k % 2 ? ice : mint, 0.26 + (1 - v) ** 8);
      }
    }
    if (j === 5) {
      const [x, y] = xy(0.632, 0.664);
      for (let k = 0; k < 29; k++) {
        const a = -Math.PI * (0.98 - 0.96 * k / 28) + sin2(t * 0.27) * 0.06;
        fan(x, y, a, 6e-3 + k % 4 * 4e-3, R * (0.29 + k % 7 * 0.1), k % 4 ? gold : ice, 0.16 + 0.51 * pulse);
      }
      for (let k = 0; k < 8; k++) {
        const p = (q) => [x + w * (q * 0.51 * cos2(0.38 * k + 1.07) + q * q * 0.18), y + h * q * q * (0.51 + 0.04 * k)];
        trace(p, 0, f, k % 2 ? ice : gold, 0.31, 1);
        beam(p, (k * 0.29 + t * 0.18) % 1, k % 2 ? ice : gold, 0.76);
      }
      glint(x, y, 18 * u, gold, 0.66 + 0.22 * sin2(t * 1.66));
    }
    c.restore();
  }
  function prismScene(c, w, h, t, u, img, key, from) {
    const { light, trace, glint, fan, clockwork, beam } = brush(c, u);
    const pop = fx("pulse", t - 0.17), open = fx("aperture", t);
    const color = ["tailorsky", "streamsky", "packetsky", "parksky", "office", "emptyset", "filmclass", "mill", "marketcart", "trade", "niche"].includes(key) ? gold : ["typeart", "catalog", "boards", "usb", "orders", "editorial", "dealer", "phonebench", "stock"].includes(key) ? mint : ice;
    c.save();
    c.globalCompositeOperation = "lighter";
    c.lineCap = "round";
    const compact = w < h;
    if (t < 1.1) {
      const x = from?.x ?? w * 0.76, y = from?.y ?? h * 0.44;
      const r = Math.hypot(Math.max(w - x, x), Math.max(h - y, y)) * open;
      trace((v) => [x + r * cos2(tau * v), y + r * sin2(tau * v)], 0, 1, color, 0.39 * (1 - open), 3, 112);
    }
    const detail = img && key !== "dorm";
    const xy = img?.xy || ((x, y) => [x * w, y * h]);
    if (detail && key === "filmclass") {
      const [x, y] = xy(0.672, 0.49), r = img.w * 0.063;
      for (let k = 0; k < 3; k++) {
        const p = (v) => [x + r * (0.57 + k * 0.07) * cos2(v * tau), y + r * (0.91 + k * 0.13) * sin2(v * tau)];
        trace(p, 0, open, k === 1 ? ice : gold, k === 1 ? 0.33 : 0.52, 1.1, 72);
        beam(p, (t * 0.096 + 0.35 * k) % 1, k === 1 ? ice : gold, 0.84, 0.125);
      }
      clockwork(x, y, r * 0.79, r * 1.21, -t * 0.21, 0, gold, 0.65, 50);
      const rot = Math.PI + 0.069 * sin2(t * 0.844);
      fan(x, y, rot, 0.198, img.w * 0.39, gold, 0.31 + 0.26 * pop);
      fan(x, y, rot - 0.11, 3e-3, img.w * 0.37, gold, 0.72);
      glint(x, y, 10 * u, gold, 0.67 + 0.23 * sin2(t * 1.6));
    } else if (detail && key === "usb") {
      const tracks = [
        [[0.4, 0.477], [0.46, 0.419], [0.469, 0.372], [0.733, 0.128], [0.815, 0.103], [0.95, -0.06]],
        [[0.51, 0.629], [0.574, 0.577], [0.626, 0.574], [0.893, 0.303], [0.924, 0.245], [1.01, 0.163]],
        [[0.562, 0.978], [0.569, 0.817], [0.677, 0.706], [0.738, 0.702], [0.938, 0.514], [0.96, 0.449], [1.035, 0.372]],
        [[0.595, 1.01], [0.602, 0.866], [0.698, 0.752], [0.761, 0.744], [0.974, 0.547], [0.99, 0.497], [1.04, 0.459]]
      ];
      for (let k = 0; k < tracks.length; k++) {
        const pts = tracks[k].map((p2) => xy(...p2)), p = interlace(pts);
        trace(p, 0, open, k % 2 ? ice : mint, 0.52, 1.5, 60);
        beam(p, (0.27 * t + k * 0.321) % 1, k === 1 ? gold : ice, 1, 0.22);
        glint(...pts[2], 3.75 * u, ice, 0.63);
      }
    } else if (detail && (key === "mill" || key === "relay")) {
      const [x, y] = key === "mill" ? xy(0.646, 0.657) : xy(0.753, 0.603);
      const speed = 1 + 0.11 * sin2(t * 2.35);
      for (let k = 0; k < 58; k++) {
        const v = (t * (0.4 + 0.65 * (k % 10) / 10) + k * 0.618) % 1, a = 2.64 + 1.23 * sin2(k * 7.3);
        const len = img.w * (0.028 + 0.092 * (0.5 + 0.5 * cos2(k * 12.43)));
        const p = (b) => [x + len * b * cos2(a), y + len * (b * sin2(a) + b * b * 0.93)];
        trace(p, Math.max(0, v - 0.137), v, k % 4 ? gold : "#ffffff", (1 - v) * 0.92, 1.4, 3);
      }
      glint(x, y, 13 * u * speed, gold, 0.67 + 0.23 * sin2(t * 5));
      light(x, y, 22 * u, gold, 0.36);
    } else if (detail && (key === "port" || key === "carlab")) {
      const truck = key === "port", yp = truck ? 0.682 : 0.335;
      for (let k = 0; k < 2; k++) {
        const [x, y] = xy(truck ? 0.8 + 0.146 * k : 0.706 + 0.055 * k, yp);
        glint(x, y, (truck ? 10 : 6) * u, ice, 0.82 + 0.11 * cos2(t * 1.45));
        fan(x, y, 1.5 + (k - 0.5) * 0.38, 0.13, h * 0.45, ice, 0.16);
      }
      for (let k = 0; k < 9; k++) {
        const p = (v) => xy(0.42 + v * (0.42 + k * 0.045), 0.688 + 0.054 * k * 0.28 + v * (0.33 - 0.032 * k));
        trace(p, 0, 1, k % 2 ? ice : gold, 0.14, 1.4);
        beam(p, (t * 0.23 + k * 0.143) % 1, k % 2 ? ice : gold, 0.85, 0.136);
      }
    } else if (detail && key === "oceanlab") {
      const [x, y] = xy(0.649, 0.224);
      fan(x, y, 0.135 + 0.18 * sin2(t * 0.726), 0.12, img.w * 0.41, gold, 0.52);
      glint(x, y, 10 * u, gold, 0.8 + 0.16 * sin2(t * 2));
    } else if (detail && key === "umbrella") {
      for (let i = 0; i < 67; i++) {
        const x = 0.54 + 0.46 * (0.5 + 0.5 * sin2(i * 123.43)), y = (t * (0.36 + 0.22 * (i % 3)) + i * 0.38) % 1;
        if (y > 0.32 && y < 0.85 && x < 0.84) continue;
        trace((v) => xy(x - 7e-3 * v, y + 0.045 * v), 0, 1, ice, 0.39, 1.05, 2);
      }
      const p = (a) => xy(0.748 + 0.167 * cos2(a * tau), 0.752 + 0.029 * sin2(a * tau));
      trace(p, 0, 1, gold, 0.43, 1.04, 66);
      beam(p, t * 0.125 % 1, gold, 0.96, 0.23);
    } else if (key !== "dorm") {
      const seed = key.split("").reduce((s, g) => s + g.charCodeAt(0), 0);
      const nr = compact ? 6 : 10, isAlbum = key.endsWith("sky");
      const base = compact ? 0.82 : isAlbum ? 0.59 : 0.765;
      for (let k = 0; k < nr; k++) {
        const p = (v) => [w * v, h * (base + 0.164 * cos2(v * 4.63 + t * 0.149 + seed * 0.016 + k * 0.057) + k * 6e-3 + 0.055 * sin2(v * 10 + t * 0.38 + 0.104 * k))];
        const hue = k === nr - 1 ? gold : color;
        trace(p, 0, 1, hue, k % 4 ? 0.09 : 0.18, k % 4 ? 1 : 1.45, 60);
        if (!(k % 4)) beam(p, (t * 0.097 + seed * 0.078 + k * 0.183) % 1, hue, 0.78, 0.082);
      }
    }
    c.restore();
  }

  // chapterMotion.js
  var pi = Math.PI;
  var turn = pi * 2;
  var cos3 = Math.cos;
  var sin3 = Math.sin;
  var clamp3 = (x) => Math.min(1, Math.max(0, x));
  var ease = (v) => 1 - (1 - clamp3(v)) ** 3;
  var daylightTones = [["#1c8bda", "#ffbe3a"], ["#0b85c8", "#f19728"], ["#fb9222", "#477ccc"], ["#ffab4e", "#e44b18"], ["#049b90", "#4e8ee4"], ["#18a6e4", "#ffbb38"]];
  var cinemaTones = [["#34dfff", "#ffbc4c"], ["#51dafa", "#ffb65b"], ["#ff9731", "#bb79ff"], ["#ffd986", "#fe7139"], ["#4affdf", "#4aaaff"], ["#74ccff", "#ffb446"]];
  function paintChapter(node, scene, still, showcase = false) {
    const cinematic = showcase === "day" ? false : showcase || document.documentElement.dataset.theme === "dark", art = node.parentElement.querySelector(".chapterScene");
    const tones = cinematic ? cinemaTones : daylightTones;
    const ctx = node.getContext("2d"), [a, b] = tones[scene], night = document.documentElement.dataset.theme === "dark" || [1, 2, 4].includes(scene);
    let w, h, u, raf = 0, clock = performance.now(), last = -120, closed = false, seed = 297 + scene * 31;
    const rnd = () => (seed = Math.imul(1664525, seed) + 1013904223 >>> 0) / 4294967296;
    const cloud = Array.from({ length: 160 }, () => Array.from({ length: 7 }, rnd));
    const plane = new Image();
    if (!cinematic && (scene === 0 || scene === 5)) {
      plane.onload = () => {
        if (still && !closed) draw(3.3);
      };
      plane.src = node.dataset.plane || "";
    }
    function size() {
      w = node.clientWidth;
      h = node.clientHeight;
      u = Math.max(0.46, Math.min(w / 1390, h / 780));
      const scale = Math.min(window.devicePixelRatio || 1, 1.7, 2350 / Math.max(w, h));
      node.width = w * scale;
      node.height = h * scale;
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      if (still) draw(3.3);
    }
    function dot(x, y, r, color, alpha) {
      if (r <= 0 || alpha <= 0) return;
      ctx.globalAlpha = clamp3(alpha);
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, turn);
      ctx.fill();
    }
    function light(x, y, r, color, alpha) {
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, color);
      g.addColorStop(0.25, color + "66");
      g.addColorStop(1, color + "00");
      ctx.globalAlpha = clamp3(alpha);
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
    }
    function star2(x, y, r, color, alpha) {
      light(x, y, r * 2.1, color, alpha * 0.7);
      dot(x, y, r * 0.18, "#ffffff", alpha);
      ctx.fillStyle = color;
      ctx.beginPath();
      for (let i = 0; i < 8; i++) {
        const ang = i * pi / 4, s = i % 2 ? 0.13 : 1;
        ctx.lineTo(x + cos3(ang) * s * r, y + sin3(ang) * s * r);
      }
      ctx.closePath();
      ctx.fill();
    }
    function stroke(x, y, x2, y2, col, alpha, width = 1) {
      ctx.globalAlpha = clamp3(alpha);
      ctx.strokeStyle = col;
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x2, y2);
      ctx.stroke();
    }
    function ellipse(x, y, rx, ry, tilt, col, opacity, wide = 1) {
      ctx.globalAlpha = opacity;
      ctx.lineWidth = wide;
      ctx.strokeStyle = col;
      ctx.beginPath();
      ctx.ellipse(x, y, rx, ry, tilt, 0, turn);
      ctx.stroke();
    }
    function line(route, begin, end, col, opacity, width = 1) {
      ctx.beginPath();
      for (let k = 0; k <= 65; k++) {
        let [x, y] = route(begin + (end - begin) * k / 65);
        ctx.lineTo(x, y);
      }
      ctx.strokeStyle = col;
      ctx.lineWidth = width;
      ctx.globalAlpha = opacity;
      ctx.stroke();
    }
    function wing(t, side) {
      const v = (t * 0.104 + 0.12) % 1, fly = (x2) => [w * (1.35 * x2 - 0.12), h * (side ? 0.89 - 0.68 * x2 + 0.12 * sin3(x2 * turn * 1.25 + 0.1) : 0.55 - 0.32 * x2 + 0.105 * sin3(x2 * turn * 1.12 + 0.2))];
      const [x, y] = fly(v), [X, Y] = fly(v + 0.01);
      ctx.setLineDash([7 * u, 10 * u]);
      line(fly, Math.max(0, v - 0.29), v, a, 0.7, 2 * u);
      ctx.setLineDash([]);
      for (let i = 0; i < 19; i++) {
        const p = fly(v - i * 4e-3);
        dot(...p, 2.6 * u, b, 1 - i / 19);
      }
      light(x, y, 40 * u, "#fff1a3", 0.58);
      if (plane.naturalWidth) {
        ctx.save();
        ctx.globalAlpha = 1;
        ctx.translate(x, y);
        ctx.rotate(Math.atan2(Y - y, X - x) + 0.45);
        const s = 99 * u;
        ctx.drawImage(plane, -s * 0.5, -s * 0.5 * plane.naturalHeight / plane.naturalWidth, s, s * plane.naturalHeight / plane.naturalWidth);
        ctx.restore();
      }
    }
    function networks(t) {
      const x = w * 0.756, y = h * 0.39;
      light(x, y, w * 0.23, a, 0.16);
      for (let k = 0; k < 14; k++) {
        const [l, m, v] = cloud[k], clr = k % 2 ? b : a, sx = x + w * (l - 0.4) * 0.56, sy = y + h * m * 0.52;
        const route = (p) => [sx + ((k % 2 ? 1.075 : -0.095) * w - sx) * p, sy + (v * 0.8 * h - sy) * p - (0.2 + 0.34 * l) * h * 4 * p * (1 - p)];
        const now = (t * (0.105 + 0.065 * v) + v) % 1;
        line(route, 0, ease(t * 0.68 + k * 0.018), clr, 0.29, 1.4 * u);
        const d = k % 2 ? now : 1 - now;
        line(route, clamp3(d + (k % 2 ? -0.046 : 0.046)), d, clr, 0.8, 2 * u);
        star2(...route(d), 7 * u, clr, 0.9);
        dot(sx, sy, 3 * u, clr, 0.98);
        light(sx, sy, 21 * u, clr, 0.74);
      }
    }
    function fracture(t) {
      const cx = w * 0.5, cy = h * 0.51;
      const flash = 1 - ease((t - 0.28) / 1.22);
      light(cx, cy, w * 0.48, "#83c9f6", 0.27);
      light(cx, cy, w * 0.26, a, 0.28 * flash);
      for (let k = 0; k < 96; k++) {
        const [z, q, r, l, dir, x, phase] = cloud[k], side = q > 0.45 ? 1 : -1;
        const ang = z * turn + 0.04 * sin3(t * 0.27 + phase * 13);
        const dist = (0.31 + 0.39 * q) * ease((t + 0.09 - r * 0.28) * 1.03);
        const X = cx + w * dist * cos3(ang), Y = cy + h * dist * sin3(ang);
        const col = side > 0 ? a : b;
        stroke(cx + (X - cx) * 0.55, cy + (Y - cy) * 0.55, X, Y, col, 0.08 + r * 0.37 * flash, u * (0.3 + x * 2));
        ctx.save();
        ctx.translate(X, Y);
        ctx.rotate(ang + (t * 0.12 + ease(t)) * side + r * 3);
        const length = u * (24 + x * x * 166);
        ctx.beginPath();
        ctx.moveTo(-length * 0.6, 0);
        ctx.lineTo(length * 0.54, -length * 0.17);
        ctx.lineTo(length * 0.12, length * (0.08 + phase * 0.37));
        ctx.closePath();
        const g = ctx.createLinearGradient(-length * 0.5, 0, length * 0.37, 0);
        g.addColorStop(0, col);
        g.addColorStop(1, "#bbdffb");
        ctx.globalAlpha = 0.23 + l * 0.44;
        ctx.fillStyle = g;
        ctx.fill();
        ctx.strokeStyle = col;
        ctx.lineWidth = u;
        ctx.stroke();
        if (k % 6 === 1) star2(-length * 0.6, 0, 9 * u, col, 1);
        ctx.restore();
      }
    }
    function team(t) {
      const portrait = w < h, cx = w * (portrait ? 0.51 : 0.778), cy = h * (portrait ? 0.658 : cinematic ? 0.409 : 0.49);
      const R = portrait ? Math.min(w * 0.42, h * 0.198) : Math.min(w * 0.197, h * 0.37);
      function spot(p, m = 1) {
        const z = p * turn + 0.08 * sin3(t * 0.72);
        return [cx + cos3(z) * R * m, cy + sin3(z) * R * m * 0.91];
      }
      const glow = 0.5 + 0.5 * cos3(t * 1.5);
      for (let j = 0; j < 3; j++) {
        const clr = j === 1 ? "#fffbe9" : "#ffb432", m = 1 + j * 0.042;
        const p = t * (j === 1 ? -0.035 : 0.04) + j * 0.32;
        line((k) => spot(k, m), 0, 1, clr, 0.32, 1.4 * u);
        line((k) => spot(k, m), p - 0.21, p, clr, 0.87, u * (2.65 - j * 0.65));
        star2(...spot(p, m), u * (10 + 4 * glow), clr, 1);
      }
      for (let j = 0; j < 8; j++) {
        const [x, y] = spot(j / 8 + 0.0625);
        const r = R * 0.139, v = clamp3((t - 1.1 - j * 0.178) / 0.66), fade = 1 - ease(v);
        if (fade > 0) {
          ctx.save();
          ctx.translate(x, y);
          ctx.scale(0.3 + 0.7 * fade, 0.3 + 0.7 * fade);
          light(0, 0, r * 1.86, "#ff951e", fade * 0.82);
          dot(0, 0, r, "#fff8df", fade);
          ellipse(0, 0, r, r, 0, "#fb9828", fade, 2.4 * u);
          dot(0, -r * 0.25, r * 0.293, "#af4014", fade);
          ctx.beginPath();
          ctx.arc(0, r * 0.53, r * 0.55, pi, turn);
          ctx.fill();
          ctx.restore();
        }
        if (v > 0 && v < 1) {
          for (let z = 0; z < 14; z++) {
            const [a1, a2, a3, a4] = cloud[j * 14 + z], s = a1 * turn, d = (1.3 + 2.4 * a2) * ease(v);
            star2(x + r * d * cos3(s), y + r * d * sin3(s) - 1.8 * r * v, (2 + a3 * 6) * u, a4 > 0.35 ? "#fffdf4" : b, 1 - v);
          }
        }
        if (v > 0) star2(x, y, u * (11 + sin3(t * 2 + j) * 4), j % 2 ? "#ff9529" : "#fffdf2", v * 0.85);
      }
    }
    function orbit(t) {
      const rx = w * 0.426, ry = h * 0.37;
      for (let k = 0; k < 4; k++) {
        const c = k % 2 ? a : b;
        const pos = (p) => [w * 0.5 + rx * (1 + k * 0.036) * cos3(turn * p), h * 0.495 + ry * (1 + k * 0.036) * sin3(turn * p) + sin3(p * turn * 3 + t * 0.37 + k * 3) * k * 6 * u];
        line(pos, 0, 1, c, 0.18, 1.3 * u);
        const f = t * 0.08 * (k % 2 ? -1 : 1) + k * 0.312;
        line(pos, f - 0.05, f, c, 0.85, 2 * u);
        star2(...pos(f), 11 * u, c, 1);
      }
    }
    function fireworks(t) {
      for (let k = 0; k < 4; k++) {
        const p = (t * 0.16 + k * 0.26) % 1;
        const x = w * (0.58 + k * 0.116), y = h * (0.18 + k % 2 * 0.21);
        const len = (75 + k * 23) * u * ease(p * 1.35);
        for (let j = 0; j < 36; j++) {
          const d = j * turn / 36, s = len * (j % 2 ? 1 : 0.72), col = j % 4 < 2 ? "#fffed7" : k % 2 ? b : "#2dc4ee";
          const dx = cos3(d) * s, dy = sin3(d) * s + 77 * u * p * p;
          stroke(x + dx * 0.7, y + dy * 0.7, x + dx, y + dy, col, (1 - p) * 0.93, 2.8 * u);
          star2(x + dx, y + dy, 4 * u, col, (1 - p) ** 0.65);
        }
      }
    }
    function draw(t, geometry) {
      ctx.clearRect(0, 0, w, h);
      ctx.save();
      if (night) ctx.globalCompositeOperation = "source-over";
      if (cinematic) prismChapter(ctx, scene, w, h, t, u, geometry || lensBox(art));
      else if (scene === 0 || scene === 5) wing(t, scene === 5);
      if (scene === 1 && !cinematic) networks(t);
      if (scene === 2) fracture(t);
      if (scene === 3) team(t);
      if (scene === 4) orbit(t);
      if (scene === 5 && !cinematic) fireworks(t);
      for (const [x, y, k, q, m, v, r] of cloud) {
        const X = x * w + u * 24 * cos3(t * 0.6 + k * 17), Y = ((y - t * 0.019 * (0.54 + q)) % 1 + 1) % 1 * h;
        const sparkle = (0.5 + 0.5 * cos3(v * 22 + t * (r + 1.3))) ** 3;
        const c = m < 0.48 ? a : m < 0.77 ? b : "#ffffff";
        if (v < 0.23) star2(X, Y, u * (2 + 8 * sparkle), c, 0.05 + 0.92 * sparkle);
        else dot(X, Y, (1 + q * 2) * u, c, 0.13 + sparkle * 0.78);
      }
      ctx.restore();
    }
    if (showcase) return mountStudy();
    function mountStudy() {
      let running = !still, seconds = still ? scene === 1 ? 3.3 : 0.58 : 0, stamp = 0, hit = -5, origin = [0.5, 0.5], pulse = 0;
      function render() {
        if (closed || !node.isConnected || !(w > 0 && h > 0 && u > 0 && art.naturalWidth > 0 && art.naturalHeight > 0)) return;
        if (!cinematic && scene !== 1 && scene !== 2) {
          draw(seconds);
          return;
        }
        const k = Math.max(w / art.naturalWidth, h / art.naturalHeight);
        const width = art.naturalWidth * k, height = art.naturalHeight * k, ox = (w - width) / 2, oy = (h - height) / 2;
        const xy = (x, y) => [ox + x * width, oy + y * height];
        const t = scene === 2 ? seconds % 5.6 : seconds;
        const phase = scene === 2 && t > 4.1 ? 4.1 * (5.6 - t) / 1.5 : t;
        draw(phase, { w: width, h: height, xy });
        ctx.save();
        ctx.globalCompositeOperation = cinematic ? "lighter" : "source-over";
        if (scene === 1) {
          const elapsed = seconds - hit;
          if (elapsed < 2.5) {
            const [X, Y] = [w * origin[0], h * origin[1]];
            const fade = (1 - elapsed / 2.5) ** 2;
            light(X, Y, 74 * u, "#fff1c3", fade * 0.91);
            for (let j = 0; j < 3; j++) {
              const q = Math.max(0, (elapsed - j * 0.115) / 1.25), r = w * (0.01 + 0.29 * ease(q));
              if (q > 0 && q < 1) ellipse(X, Y, r, r * 0.51, -0.24, cinematic ? j % 2 ? "#ffcf84" : "#80ebff" : j % 2 ? "#dc8527" : "#067db8", (1 - q) * 0.76, 2 * u);
            }
          }
          for (let j = 0; j < 11; j++) {
            const [l, m, v] = cloud[j];
            const a2 = xy(0.48 + 0.39 * l, 0.28 + m * 0.48), b2 = xy(0.545 + 0.47 * v, 0.1 + 0.77 * l);
            const path = (k2) => [a2[0] + (b2[0] - a2[0]) * k2, a2[1] + (b2[1] - a2[1]) * k2 - 4 * k2 * (1 - k2) * (0.096 + 0.16 * m) * h];
            const f = (l + seconds * (0.134 + 0.115 * m) + pulse) % 1, col = cinematic ? j % 2 ? "#75daff" : "#ffc56c" : j % 2 ? "#127ab8" : "#f5a128";
            line(path, 0, 1, col, 0.19, u * 1.27);
            for (let k2 = 0; k2 < 6; k2++) line(path, Math.max(0, f - (k2 + 1) * 0.023), Math.max(0, f - k2 * 0.023), col, 0.81 - k2 * 0.13, u * 2.5);
            star2(...path(f), u * 7.6, col, Math.sin(f * pi) ** 0.52);
            light(...path(f), 24 * u, col, 0.48 * Math.sin(f * pi));
          }
          pulse += 0.018 * clamp3(1 - (seconds - hit) / 1.36);
        } else if (scene === 2) {
          const z = clamp3(phase / 1.32), s = 1 - (1 - z) ** 3;
          const cx = w * (0.5 + (origin[0] - 0.5) * (1 - s)), cy = h * (0.5 + (origin[1] - 0.5) * (1 - s));
          light(cx, cy, w * 0.36, "#ffdfa4", (1 - s) * 0.66);
          for (let i = 0; i < 48; i++) {
            const [p, c, f, m, d, k2, r] = cloud[i + 96], a2 = p * turn;
            const stretch = s * (0.18 + 0.48 * c), scale = (0.5 + 0.6 * m) * (1 + 0.48 * s) * u;
            const X = cx + cos3(a2) * stretch * w, Y = cy + sin3(a2) * stretch * h + (z * z - 0.52 * z) * d * h * 0.13;
            const len = scale * (18 + 96 * f), angle = a2 + phase * (0.22 + f) * 1.33;
            ctx.save();
            ctx.translate(X, Y);
            ctx.rotate(angle);
            ctx.scale(1, Math.cos(phase * 2.3 + k2 * 12) * 0.86);
            const color = cinematic ? i % 3 === 0 ? "#ffe6a9" : i % 3 === 1 ? "#89efff" : "#d89cff" : ["#ec9f40", "#1d97d3", "#7272da"][i % 3];
            const g = ctx.createLinearGradient(-len * 0.64, 0, len * 0.42, len * 0.12);
            g.addColorStop(0, color + "00");
            g.addColorStop(0.56, color + "40");
            g.addColorStop(0.82, "#ffffffaa");
            g.addColorStop(1, color + "30");
            ctx.beginPath();
            ctx.moveTo(-len * 0.7, -0.18 * len);
            ctx.lineTo(0.68 * len, 0.04 * len);
            ctx.lineTo(len * 0.22, len * (0.22 + 0.25 * r));
            ctx.closePath();
            ctx.globalAlpha = 0.43 + r * 0.46;
            ctx.fillStyle = g;
            ctx.fill();
            stroke(-len * 0.7, -len * 0.18, 0.68 * len, 0.04 * len, color, 0.85, 1.65 * u);
            stroke(0.68 * len, 0.04 * len, len * 0.22, len * (0.22 + 0.25 * r), "#fffbd2", 0.83, 1.1 * u);
            if (i % 4 === 0) star2(len * 0.68, len * 0.04, 10 * u, color, 0.74);
            ctx.restore();
          }
        }
        ctx.restore();
      }
      function resize() {
        if (closed) return;
        w = node.clientWidth;
        h = node.clientHeight;
        if (!w || !h) return;
        const dpr = Math.min(devicePixelRatio || 1, 2, 1850 / w);
        u = Math.max(0.36, Math.min(w / 1360, h / 765));
        node.width = w * dpr;
        node.height = h * dpr;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        if (art.naturalWidth) render();
      }
      function tick(now) {
        raf = 0;
        if (!running || closed || document.hidden) return;
        if (!stamp || now - stamp >= 30) {
          const dt = stamp ? Math.min(0.08, (now - stamp) / 1e3) : 0;
          stamp = now;
          seconds += dt;
          if (art.naturalWidth) render();
        }
        raf = requestAnimationFrame(tick);
      }
      function update(active) {
        cancelAnimationFrame(raf);
        stamp = 0;
        running = active;
        if (active && !document.hidden) raf = requestAnimationFrame(tick);
      }
      function trigger(x = 0.5, y = 0.5) {
        origin = [x, y];
        if (scene === 2) seconds = 0;
        hit = seconds;
        if (art.naturalWidth) render();
      }
      const ro = new ResizeObserver(resize), visibility = () => update(running);
      ro.observe(node);
      art.addEventListener("load", resize);
      document.addEventListener("visibilitychange", visibility);
      resize();
      update(running);
      return { update, trigger, seek(t) {
        seconds = t;
        hit = -5;
        origin = [0.5, 0.5];
        pulse = 0;
        stamp = 0;
        render();
      }, destroy() {
        closed = true;
        update(false);
        ro.disconnect();
        art.removeEventListener("load", resize);
        document.removeEventListener("visibilitychange", visibility);
      } };
    }
    function frame(now) {
      if (closed) return;
      if (now - last > (now - clock < 2e3 ? 14 : 33)) {
        draw((now - clock) / 1e3);
        last = now;
      }
      raf = requestAnimationFrame(frame);
    }
    const ready = () => {
      if (!closed && still) draw(3.3);
    };
    if (cinematic && art && !art.complete) art.addEventListener("load", ready, { once: true });
    size();
    window.addEventListener("resize", size);
    if (!still) raf = requestAnimationFrame(frame);
    return () => {
      closed = true;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", size);
      plane.onload = null;
      art?.removeEventListener("load", ready);
    };
  }

  // entrySky.js
  var tau2 = 2 * Math.PI;
  var { sin: sin4, cos: cos4, min, max, abs, pow, exp, sqrt } = Math;
  var clamp4 = (v) => max(0, min(1, v));
  function random(seed) {
    return () => {
      seed = Math.imul(1664525, seed) + 1013904223 >>> 0;
      return seed / 4294967296;
    };
  }
  function noise(rnd) {
    const m = Float32Array.from({ length: 65536 }, rnd);
    return (x, y) => {
      const i = Math.floor(x), j = Math.floor(y), k = i + 256 * j & 65535;
      let u = x - i, v = y - j;
      u *= u * (3 - 2 * u);
      v *= v * (3 - 2 * v);
      return (1 - v) * ((1 - u) * m[k] + u * m[k + 1 & 65535]) + v * ((1 - u) * m[k + 256 & 65535] + u * m[k + 257 & 65535]);
    };
  }
  function entrySky(root, canvas, options) {
    const { night, duel } = options;
    const base = document.createElement("canvas"), front = canvas.getContext("2d", { alpha: false }), ctx = base.getContext("2d", { alpha: false });
    let w = 0, h = 0, dp = 1, mobile = false, rnd, stars, fields, centres = [], raf = 0, last = 0, disposed = false;
    let frozen = options.still, t = options.still ? 5 : 0, valid = false, visibility = true;
    const colors = night ? ["#42dffa", "#638dff", "#ad89ff", "#ff9c67", "#ffbd54"] : ["#0185b4", "#346fe1", "#7c60e2", "#df593b", "#ec8b0f"];
    const white = night ? "#fff8e1" : "#ffffff";
    function line(g, x1, y1, x2, y2, c, a = 1, size = 1) {
      g.strokeStyle = c;
      g.lineWidth = size;
      g.globalAlpha = clamp4(a);
      g.beginPath();
      g.moveTo(x1, y1);
      g.lineTo(x2, y2);
      g.stroke();
    }
    function light(g, x, y, rx, ry, c, a, ang = 0) {
      if (rx <= 0 || ry <= 0) return;
      g.save();
      g.translate(x, y);
      g.rotate(ang);
      g.scale(rx, ry);
      const f = g.createRadialGradient(0, 0, 0, 0, 0, 1);
      f.addColorStop(0, c);
      f.addColorStop(0.17, c + "b0");
      f.addColorStop(0.54, c + "33");
      f.addColorStop(1, c + "00");
      g.globalAlpha = clamp4(a);
      g.fillStyle = f;
      g.fillRect(-1, -1, 2, 2);
      g.restore();
    }
    function star2(g, x, y, d, c, a) {
      light(g, x, y, d, d, c, 0.3 * a);
      light(g, x, y, d * 2.3, d * 0.044, c, 0.84 * a);
      light(g, x, y, d * 0.05, d * 0.88, white, 0.94 * a);
      light(g, x, y, d * 0.27, d * 0.27, white, a);
    }
    function pixel(g, x, y, r, c, a) {
      g.globalAlpha = clamp4(a);
      g.fillStyle = c;
      if (r < 1) g.fillRect(x - r, y - r, r * 2, r * 2);
      else {
        g.beginPath();
        g.arc(x, y, r, 0, tau2);
        g.fill();
      }
    }
    function ellipse(g, x, y, rx, ry, angle, c, a, thick = 1, start = 0, len = tau2) {
      g.beginPath();
      g.lineWidth = thick;
      g.globalAlpha = clamp4(a);
      g.strokeStyle = c;
      g.ellipse(x, y, rx, ry, angle, start, start + len);
      g.stroke();
    }
    function nebula() {
      const cloud = document.createElement("canvas");
      cloud.width = mobile ? 240 : 480;
      cloud.height = Math.round(cloud.width * h / w);
      const g = cloud.getContext("2d"), im = g.createImageData(cloud.width, cloud.height), a = im.data, N = noise(rnd);
      for (let j = 0, offset = 0; j < cloud.height; j++) for (let i = 0; i < cloud.width; i++) {
        const u = i / cloud.width, v = j / cloud.height, x = 12 + u * 4.3, y = 25 + v * 3;
        let k = N(x * 1.3, y * 2.1);
        let swirl = 0, p = 1;
        for (let n = 0; n < 6; n++) {
          swirl += (N((x + k * 0.42) * p, (y + k * 0.56) * p) - 0.5) / p ** 0.84;
          p *= 2.17;
        }
        const d = duel ? v - 0.5 + 0.095 * sin4(4 * u + k * 2) : v - 0.69 + 0.51 * u;
        const f = exp(-abs(d + swirl * 0.37) * 6) * (0.58 + 0.42 * k);
        const g2 = clamp4(0.4 + swirl * 0.86) * f, hot = clamp4((u - 0.45) * 2);
        if (night) {
          a[offset++] = 3 + g2 * (10 + hot * 72) + k * 2;
          a[offset++] = 9 + g2 * (54 - hot * 18) + k * 4;
          a[offset++] = 24 + g2 * (104 - hot * 36) + k * 8;
        } else {
          a[offset++] = 239 + (hot - 0.62) * 30 - g2 * (70 - 96 * hot);
          a[offset++] = 248 - hot * 5 - g2 * (27 + 4 * hot);
          a[offset++] = 254 - hot * 18 + g2 * (4 - hot * 52);
        }
        a[offset++] = 255;
      }
      g.putImageData(im, 0, 0);
      ctx.imageSmoothingEnabled = true;
      ctx.globalAlpha = 1;
      ctx.drawImage(cloud, 0, 0, w, h);
      ctx.globalCompositeOperation = night ? "lighter" : "source-over";
      const U = min(w, h) / 768;
      for (let i = 0; i < (mobile ? 740 : 1850); i++) {
        const x = w * rnd(), y = h * rnd(), z = rnd() ** 5, s = 0.35 + z * (0.2 + U * 0.55);
        let c = rnd() < 0.83 ? night ? "#b2e3ff" : "#377ac5" : colors[4];
        pixel(ctx, x, y, s, c, (0.07 + 0.7 * z) * (night ? 1 : 0.42));
        if (z > 0.85 && i % 4 === 0) stars.push({ x, y, c, size: (4 + rnd() * 6) * max(0.8, U), phase: rnd() * tau2 });
      }
    }
    function iris({ x, y, r }, kind, index) {
      const gate = kind === "gate", hole = kind === "hole", b = gate ? colors[0] : colors[index], c = gate ? colors[4] : b;
      const rr = hole ? r * 0.86 : r;
      ctx.save();
      light(ctx, x, y, rr * 2.45, rr * 1.98, b, night ? 0.22 : 0.29);
      if (gate) light(ctx, x + rr * 0.68, y, rr * 1.56, rr * 1.55, c, 0.34);
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1;
      const fill = ctx.createRadialGradient(x - rr * 0.08, y + rr * 0.1, 0, x, y, rr);
      fill.addColorStop(0, night ? "#071126" : "#ffffff");
      fill.addColorStop(0.61, night ? "#060f25" : "#f7fcff");
      fill.addColorStop(0.91, night ? "#142541" : "#e3edff");
      fill.addColorStop(1, night ? "#0b1122" : "#ffffff");
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.arc(x, y, rr, 0, tau2);
      ctx.fill();
      ctx.globalCompositeOperation = night ? "lighter" : "source-over";
      if (gate) {
        for (const sign of [-1, 1]) light(ctx, x + sign * rr * 0.76, y, rr * 0.3, rr * 0.76, sign < 0 ? b : c, 0.46);
      }
      for (let j = 0; j < (hole ? 56 : 22); j++) {
        const start = rnd() * tau2, angle = start + 0.18;
        const col = gate && cos4(angle) > 0 ? c : b;
        ellipse(ctx, x, y, rr * (1 + 0.095 * rnd()), rr * (1 + 0.095 * rnd()), 0, col, rnd() * 0.35 + 0.08, rnd() * 1.4 + 0.35, start, 0.1 + rnd() * 0.97);
      }
      for (const sign of [-1, 1]) {
        const col = sign === -1 ? b : c;
        const start = sign === -1 ? Math.PI * 0.5 : -Math.PI * 0.5;
        for (let j = 0; j < 10; j++) ellipse(ctx, x, y, rr, rr, 0, col, 0.035, (j + 1) * rr * 0.028, start, Math.PI);
        ellipse(ctx, x, y, rr, rr, 0, col, 0.98, max(1.7, rr * 0.026), start, Math.PI);
        ellipse(ctx, x, y, rr * 0.959, rr * 0.959, 0, col, 0.6, 0.7, start, Math.PI);
        ellipse(ctx, x, y, rr, rr, 0, white, night ? 0.92 : 0.95, 0.85, start, Math.PI);
      }
      const dial = hole ? 1.175 : 1.19;
      ellipse(ctx, x, y, rr * dial, rr * dial, 0, b, 0.32, 0.68);
      for (let i = 0; i < (hole ? 160 : 80); i++) {
        const a = tau2 * i / (hole ? 160 : 80), c0 = rr * (dial + 0.02), c1 = rr * (dial + (i % 10 === 0 ? 0.094 : i % 5 === 0 ? 0.066 : 0.04));
        line(ctx, x + c0 * cos4(a), y + c0 * sin4(a), x + c1 * cos4(a), y + c1 * sin4(a), gate && cos4(a) > 0 ? c : b, i % 5 === 0 ? 0.73 : 0.37, i % 5 === 0 ? 1 : 0.55);
      }
      ctx.restore();
    }
    function bridge(p, i) {
      const { x, y, r, left, right } = p;
      iris(p, "gate", i);
      for (const sign of [-1, 1]) {
        let track = function(u, k, phase) {
          const m = sin4(u * Math.PI), v = sin4(u * 5.3 + phase + i * 2.55);
          return y + amp * (0.35 * sin4(u * 5 + i * 2.6) * m + k * m ** 0.72 * (0.19 + 0.75 * v) + 0.07 * k + 0.07 * sin4(u * 9 + phase) * m);
        };
        const col = sign < 0 ? colors[0] : colors[4], col2 = sign < 0 ? night ? "#2e69ff" : "#1461d1" : night ? "#ff6930" : "#cb471a";
        const end = sign < 0 ? left : right, contact = x + sign * r, dx = end - contact;
        const amp = mobile ? r * 0.35 : r * 0.92;
        light(ctx, (contact + end) * 0.5, y, abs(dx) * 0.74, r * 0.42, col, 0.16);
        if (sign > 0) light(ctx, end, y, r * 0.58, r * 0.26, col, 0.22);
        for (let j = 0; j < (mobile ? 50 : 110); j++) {
          const k = (rnd() - 0.5) * 1.52, a = rnd() * 0.58 + (j % 4 === 0 ? 1.6 : 0);
          ctx.beginPath();
          for (let n = 0; n <= 72; n++) {
            const u = n / 72;
            ctx.lineTo(contact + dx * u, track(u, k, a));
          }
          ctx.globalAlpha = (night ? 0.08 : 0.1) + rnd() * 0.14;
          ctx.strokeStyle = j % 4 ? col : col2;
          ctx.lineWidth = 0.3 + rnd() * 0.75;
          ctx.stroke();
        }
        for (let j = 0; j < 7; j++) {
          let k = 0.18 * sin4(j * 32);
          ctx.beginPath();
          for (let n = 0; n <= 96; n++) ctx.lineTo(contact + dx * n / 96, track(n / 96, k, 0.3));
          ctx.globalAlpha = 0.32;
          ctx.strokeStyle = j % 3 === 1 ? white : col;
          ctx.lineWidth = 1.02;
          ctx.stroke();
        }
        for (let j = 0; j < (mobile ? 80 : 460); j++) {
          const u = rnd(), k = (rnd() - 0.5) * 1.92;
          pixel(ctx, contact + dx * u, track(u, k, rnd() * 1.4) + (rnd() - 0.5) * r * 0.58, rnd() * 0.97 + 0.16, col, rnd() * 0.75);
        }
        if (sign < 0) {
          for (let j = 0; j < (mobile ? 40 : 142); j++) {
            const ang = (rnd() - 0.5) * 1.73, r0 = r * (1 + rnd() ** 3 * 0.68), r1 = r0 + r * rnd() ** 2 * 0.28;
            line(ctx, x - r0 * cos4(ang), y + r0 * sin4(ang), x - r1 * cos4(ang), y + r1 * sin4(ang), j % 3 ? col : white, rnd() * 0.65, 0.64);
          }
          ellipse(ctx, x, y, r * 1.29, r * 1.29, 0, col, 0.96, 2.5, Math.PI - 0.62, 1.24);
          ellipse(ctx, x, y, r * 1.34, r * 1.34, 0, col, 0.75, 0.95, Math.PI - 0.51, 1.02);
        } else {
          const k = min(abs(dx) * 0.19, r * 0.21);
          for (let z = 0; z < 2; z++) {
            const xo = end - z * k * 1.02;
            for (const d of [-1, 1]) line(ctx, xo - k * 0.7, y + d * k * 0.69, xo, y, col, 1, 2.5);
          }
        }
        star2(ctx, contact, y, r * 0.54, col, 1);
        fields.push((g, t2) => {
          for (let strand = 0; strand < (mobile ? 3 : 11); strand++) {
            const frequency = 0.93 + 0.037 * strand, phase = t2 * frequency + strand * 0.41;
            const intensity = 0.13 + 0.19 * (0.5 + 0.5 * cos4(phase));
            g.beginPath();
            for (let f = 0; f <= 34; f++) {
              const u = f / 34;
              g.lineTo(contact + dx * u, track(u, 0.41 * cos4(phase + u), 0.45 + 0.73 * sin4(phase * 0.67)));
            }
            g.globalAlpha = intensity;
            g.strokeStyle = strand % 3 ? col : col2;
            g.lineWidth = 0.8 + 0.5 * sin4(phase);
            g.stroke();
          }
          for (let j = 0; j < (mobile ? 12 : 39); j++) {
            let u = (1 + t2 * (0.23 + j % 7 * 0.051) + j * 0.61803) % 1;
            if (sign < 0) u = 1 - u;
            const k = 0.43 * cos4(45 * j), a = 0.25 + 0.22 * sin4(j);
            const xp = contact + dx * u, yp = track(u, k, a);
            const u0 = clamp4(u - 0.045 * sign);
            line(g, contact + dx * u0, track(u0, k, a), xp, yp, col, 0.7, 1);
            pixel(g, xp, yp, 0.96 + 0.5 * sin4(21 * j), night ? white : col, 0.98);
          }
          const burst = sin4(t2 * 3.1 + sign + i * 1.9) * 0.5 + 0.5;
          star2(g, contact, y, r * (0.3 + 0.43 * burst), col, 0.55 + burst * 0.38);
        });
      }
    }
    function orbits(p, i, hole = false) {
      const { x, y, r } = p, c = colors[i], radius = r * (hole ? 0.86 : 1);
      fields.push((g, t2) => {
        for (let j = 0; j < (hole ? 9 : 3); j++) {
          const a = (j % 2 ? 1 : -1) * t2 * (0.39 + j % 3 * 0.35) + i + j * 2.78;
          const q = radius * (1.105 + j % 4 * 0.041);
          ellipse(g, x, y, q, q, 0, c, 0.74, 0.99, a - 0.39, 0.39);
          const cx = x + cos4(a) * q, cy = y + sin4(a) * q;
          pixel(g, cx, cy, hole ? 1.5 : 1.13, night ? white : c, 1);
          light(g, cx, cy, 9, 9, c, 0.78);
        }
      });
    }
    function crown(p) {
      const { x, y } = p, r = p.r * 0.86, slant = -0.29;
      light(ctx, x, y, r * 3.6, r * 2.44, colors[4], night ? 0.32 : 0.52, slant);
      const hue = [colors[4], night ? "#ff7c36" : "#b54712", night ? "#ffdf93" : "#ffbd45", night ? "#fcd0a1" : "#8f473e"];
      for (let i = 0; i < 416; i++) {
        const radius = (1.02 + pow(rnd(), 2.2) * 2.01) * r, st = rnd() * tau2;
        ellipse(ctx, x, y, radius, radius * (0.19 + rnd() * 0.22), slant + 0.11 * sin4(i), hue[i % 4], (0.08 + rnd() * 0.18) * r / radius, 0.3 + rnd() * 0.75, st, rnd() * 2.1);
      }
      for (let i = 0; i < 4500; i++) {
        const a = rnd() * tau2, b = rnd(), q = r * (1 + pow(b, 2.7) * 1.86);
        const X = q * cos4(a), Y = q * sin4(a) * (0.2 + 0.54 * pow(rnd(), 2));
        pixel(ctx, x + X * cos4(slant) - Y * sin4(slant), y + Y * cos4(slant) + X * sin4(slant), 0.2 + rnd() ** 4 * 1.05, hue[i % 4], rnd() * 0.85);
      }
      const gold2 = colors[4];
      for (let k = 0; k < 540; k++) {
        const a = rnd() * tau2, rv = r * (1 + 0.28 * rnd() ** 3), d = rv + r * (0.06 + rnd() ** 4 * 0.85);
        line(ctx, x + rv * cos4(a), y + rv * sin4(a), x + d * cos4(a + 0.05), y + d * sin4(a + 0.05), hue[k % 4], 0.035 + rnd() * 0.18, 0.3 + rnd() * 0.7);
      }
      iris(p, "hole", 4);
      for (let i = 0; i < 180; i++) {
        const off = rnd() ** 2 * 0.4, a = rnd() * tau2;
        const q = r * (1 + off);
        ellipse(ctx, x, y, q, q, 0, hue[i % 4], 0.045 + (0.41 - off) * 0.57, 0.35 + rnd(), a, 0.06 + rnd() * 0.63);
      }
      for (let j = 0; j < 4; j++) {
        const a = slant + (0.03 + j * 0.03), q = r * (1.37 + j * 0.26);
        ellipse(ctx, x, y, q, r * (1.02 + j * 0.06), a, colors[4], 0.58, 0.72, 0, Math.PI);
      }
      star2(ctx, x + r * cos4(slant + Math.PI), y + r * sin4(slant + Math.PI), r * 0.64, gold2, 0.78);
      star2(ctx, x + r * cos4(-0.81), y + r * sin4(-0.81), r * 0.56, gold2, 0.84);
      orbits(p, 4, true);
      fields.push((g, t2) => {
        for (let i = 0; i < 125; i++) {
          const angle = i * 55.71 + t2 * 0.23 * (1 + i % 8 * 0.1), q = r * (1.04 + i % 13 * 0.099), X = q * cos4(angle), Y = q * 0.33 * sin4(angle);
          if (X * X + Y * Y < r * r * 1.08) continue;
          pixel(g, x + X * cos4(slant) - Y * sin4(slant), y + Y * cos4(slant) + X * sin4(slant), 0.42 + i % 7 * 0.135, hue[i % 4], 0.46 + 0.43 * sin4(i * tau2 / 7 + t2 * 3));
        }
        star2(g, x + r * cos4(slant + Math.PI), y + r * sin4(slant + Math.PI), r * (0.52 + 0.21 * sin4(t2 * 1.63)), gold2, 0.64);
      });
    }
    function arcs() {
      for (let i = 0; i < 4; i++) {
        const a = centres[i], b = centres[i + 1], dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy);
        const n = mobile ? 12 : 42;
        const path = (u, k, offset = 0) => {
          const f = sin4(Math.PI * u), sep = mobile ? 0.17 : 0.255;
          const bend = dist * sep * f * (k + 0.4 * sin4(i * 2 + u * 4.5 + offset));
          return [a.x + dx * u - dy * bend / dist, a.y + dy * u + dx * bend / dist];
        };
        const lineColor = ctx.createLinearGradient(a.x, a.y, b.x, b.y);
        lineColor.addColorStop(0, colors[i]);
        lineColor.addColorStop(1, colors[i + 1]);
        for (let j = 0; j < n; j++) {
          const k = rnd() - 0.52, z = rnd() * 0.8;
          ctx.beginPath();
          for (let l = 0; l <= 66; l++) ctx.lineTo(...path(l / 66, k, z));
          ctx.strokeStyle = lineColor;
          ctx.globalAlpha = 0.1 + rnd() * 0.16;
          ctx.lineWidth = 0.55 + rnd() * 0.45;
          ctx.stroke();
        }
        for (let j = 0; j < 300; j++) {
          const [x, y] = path(rnd(), rnd() * 1.6 - 0.9, rnd());
          pixel(ctx, x, y, 0.2 + 0.68 * rnd(), colors[i], rnd() * 0.75 + 0.1);
        }
        fields.push((g, t2) => {
          for (let j = 0; j < (mobile ? 6 : 14); j++) {
            const u = (t2 * (0.17 + j * 0.016) + i * 0.44 + j * 0.618) % 1;
            if (u * dist < a.r * 1.05 || (1 - u) * dist < b.r * (i === 3 ? 0.92 : 1.04)) continue;
            const [xp, yp] = path(u, 0.38 * cos4(j * 31), 0.2);
            line(g, ...path(u - 0.045, 0.38 * cos4(j * 31), 0.2), xp, yp, colors[i + 1], 0.94, 1.15);
            pixel(g, xp, yp, 1.24, night ? white : colors[i], 1);
          }
        });
      }
      if (!mobile) crown(centres[4]);
      else {
        const { x, y, r } = centres[4];
        light(ctx, x, y, r * 5, r * 3.1, colors[4], 0.45);
        for (let k = 0; k < 55; k++) ellipse(ctx, x, y, r * (1.32 + rnd() * 1.5), r * (0.67 + rnd() * 0.46), -0.37 + 0.1 * rnd(), colors[4], 0.16, 0.68, tau2 * rnd(), 1.5 + rnd() * 2);
        for (let k = 0; k < 250; k++) {
          const a = rnd() * tau2, q = r * (1 + rnd() ** 2 * 1.4);
          pixel(ctx, x + q * cos4(a), y + 0.6 * q * sin4(a) - 0.32 * q * cos4(a), 0.43 + rnd() * 0.58, colors[4], rnd() * 0.71);
        }
      }
      centres.forEach((p, i) => {
        if (i === 4 && !mobile) return;
        iris(p, "path", i);
        orbits(p, i);
        star2(ctx, p.x - p.r * 0.67, p.y - p.r * 0.74, p.r * 0.65, colors[i], 0.9);
      });
    }
    function paint() {
      if (!valid || disposed) return;
      if (t < 3.15 || !root.dataset.resolved) {
        let fade = function(start, len) {
          const v = clamp4((t - start) / len);
          return 1 - (1 - v) ** 3;
        };
        root.style.setProperty("--ag-text", fade(0, 0.45));
        root.style.setProperty("--ag-line", fade(duel ? 0.44 : 0.8, 0.55));
        root.style.setProperty("--ag-claim", fade(1.23, 0.58));
        root.style.setProperty("--ag-gilt", 100 * clamp4((t - 1.4) / 1.38) + "%");
        root.querySelectorAll(".agStep,.agLine").forEach((node, i) => node.style.setProperty("--ag-on", fade(0.12 + i * (duel ? 0.21 : 0.135), 0.54)));
        if (t >= 3) root.dataset.resolved = "yes";
      }
      front.setTransform(dp, 0, 0, dp, 0, 0);
      front.globalCompositeOperation = "source-over";
      front.globalAlpha = 1;
      front.drawImage(base, 0, 0, w, h);
      front.globalCompositeOperation = night ? "lighter" : "source-over";
      for (const s of stars) star2(front, s.x, s.y, s.size, s.c, 0.37 + sin4(s.phase + t * 1.5) * 0.32);
      for (const f of fields) f(front, t);
      if (duel) centres.forEach((p, i) => orbitsOnce(front, p, i, t));
      else {
        const dest = centres[4];
        const amount = exp(-((t - 1.48) ** 2) / 0.065);
        for (let j = 0; j < 4; j++) {
          const f = (t - 0.155 - j * 0.216) / 0.32;
          if (f < 0 || f > 1) continue;
          const a = centres[j], b = centres[j + 1], cx = a.x + (b.x - a.x) * f, cy = a.y + (b.y - a.y) * f;
          star2(front, cx, cy, Math.max(12, a.r * 1.32), colors[j + 1], sin4(f * Math.PI));
        }
        if (amount > 4e-3) light(front, dest.x, dest.y, dest.r * 2.8, dest.r * 1.72, colors[4], amount * 0.27);
      }
      front.globalAlpha = 1;
    }
    function orbitsOnce(g, p, i, clock) {
      for (let j = 0; j < 4; j++) {
        const a = (j % 2 ? 1 : -1) * clock * (0.63 + j % 3 * 0.39) + i + j * 2.15, q = p.r * (1.11 + j * 0.044);
        const c = colors[cos4(a) > 0 ? 4 : 0];
        ellipse(g, p.x, p.y, q, q, 0, c, 0.85, 1.03, a - 0.52, 0.52);
        light(g, p.x + q * cos4(a), p.y + q * sin4(a), 11, 11, c, 0.71);
      }
    }
    function layout() {
      if (disposed) return;
      const rect = canvas.getBoundingClientRect(), width = rect.width, height = rect.height;
      if (!width || !height) return;
      const pts = Array.from(root.querySelectorAll("[data-sun]"), (el) => {
        const q = el.getBoundingClientRect(), pt = { x: q.left + q.width / 2 - rect.left, y: q.top + q.height / 2 - rect.top, r: q.width / 2 };
        if (duel) {
          pt.left = el.previousElementSibling.getBoundingClientRect().right - rect.left + min(22, width * 0.022);
          pt.right = el.nextElementSibling.getBoundingClientRect().left - rect.left - min(22, width * 0.022);
        }
        return pt;
      });
      if (pts.length !== (duel ? 2 : 5) || pts.some((p) => !p.r)) return;
      if (valid && w === width && h === height && JSON.stringify(centres) === JSON.stringify(pts)) return;
      valid = true;
      w = width;
      h = height;
      mobile = w / h <= 1.2;
      centres = pts;
      dp = min(window.devicePixelRatio || 1, 2, Math.sqrt(26e5 / (w * h)));
      canvas.width = base.width = Math.round(w * dp);
      canvas.height = base.height = Math.round(h * dp);
      ctx.setTransform(dp, 0, 0, dp, 0, 0);
      ctx.lineCap = "round";
      fields = [];
      stars = [];
      rnd = random(duel ? 4246 : 4587);
      nebula();
      if (duel) centres.forEach(bridge);
      else arcs();
      paint();
    }
    function step(ts) {
      if (frozen || disposed || !visibility) return;
      if (!last) last = ts;
      if (ts - last >= (mobile ? 39 : 30)) {
        t += min(80, ts - last) * 1e-3;
        last = ts;
        paint();
      }
      raf = requestAnimationFrame(step);
    }
    function sync() {
      cancelAnimationFrame(raf);
      last = 0;
      visibility = !document.hidden && (!document.querySelector("dialog[open]") || root.closest("dialog[open]"));
      if (!disposed && visibility && !frozen) raf = requestAnimationFrame(step);
    }
    const observer = new ResizeObserver(layout);
    observer.observe(root);
    const modal = new MutationObserver(sync);
    modal.observe(document.body, { attributes: true, childList: true, subtree: true, attributeFilter: ["open"] });
    document.addEventListener("visibilitychange", sync);
    document.fonts?.ready.then(layout);
    layout();
    sync();
    return { layout, pause(value) {
      frozen = value;
      sync();
    }, dispose() {
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      modal.disconnect();
      document.removeEventListener("visibilitychange", sync);
      base.width = base.height = 1;
    } };
  }

  // gallery-entry.js
  var displayImage = () => imagePlane;
  var imagePlane;
  var TAU2 = Math.PI * 2;
  var mix = (a, b, t) => a + (b - a) * t;
  function spline(nodes, t) {
    const m = nodes.length - 1, q = Math.max(0, Math.min(m - 1e-5, t * m)), i = Math.floor(q), u = q - i;
    const a = nodes[Math.max(0, i - 1)], b = nodes[i], c = nodes[i + 1], d = nodes[Math.min(m, i + 2)];
    return [0, 1].map((k) => 0.5 * (2 * b[k] + (-a[k] + c[k]) * u + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * u * u + (-a[k] + 3 * b[k] - 3 * c[k] + d[k]) * u * u * u));
  }
  function center(el) {
    const r = el.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2];
  }
  var seeded = (seed) => {
    let a = seed;
    return () => (a = Math.imul(1664525, a) + 1013904223 >>> 0) / 4294967296;
  };
  function haze(ctx, x, y, r, rgb, p = 1) {
    if (r <= 0 || p <= 1e-3) return;
    const c = ctx.createRadialGradient(x, y, 0.01, x, y, r);
    c.addColorStop(0, "rgba(" + rgb + "," + p + ")");
    c.addColorStop(0.28, "rgba(" + rgb + "," + p * 0.35 + ")");
    c.addColorStop(1, "rgba(" + rgb + ",0)");
    ctx.fillStyle = c;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
  function ray(ctx, x, y, X, Y, col, width) {
    ctx.lineWidth = width;
    ctx.strokeStyle = col;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(X, Y);
    ctx.stroke();
  }
  function dazzle(ctx, x, y, r, a, warm) {
    const color = warm ? "255,193,32" : "255,255,255";
    ctx.globalAlpha = Math.max(0, Math.min(1, a));
    haze(ctx, x, y, 4 * r, color, 0.48);
    ctx.fillStyle = "rgb(" + color + ")";
    ctx.beginPath();
    ctx.moveTo(x - r, y);
    ctx.quadraticCurveTo(x, y, x, y - 1.5 * r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.quadraticCurveTo(x, y, x, y + 1.5 * r);
    ctx.quadraticCurveTo(x, y, x - r, y);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  function trail(ctx, list, style, width, dashes = []) {
    if (list.length < 2) return;
    ctx.strokeStyle = style;
    ctx.beginPath();
    ctx.lineWidth = width;
    ctx.setLineDash(dashes);
    ctx.moveTo(...list[0]);
    list.slice(1).forEach((a) => ctx.lineTo(...a));
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function lightmap(node, config) {
    imagePlane = config.image;
    let holdAt = 0, skipTime = 0;
    const { n, i, from, motion, play, back, art } = config;
    const cinematic = document.documentElement.dataset.theme === "dark";
    const map = n === 0, album = n === 1 && i > 0 && i <= 4, night = document.documentElement.dataset.theme === "dark" || document.querySelector(".cinema.ribbons") !== null;
    if (!motion) {
      const c = node.getContext("2d");
      c?.clearRect(0, 0, node.width, node.height);
      return;
    }
    const ctx = node.getContext("2d"), seed = seeded(304 + n * 173), plane = new Image();
    if (!ctx) return;
    plane.src = displayImage("plane");
    let raf, t0, prev = -1, win, ht, scale, dot, route, frame = 0, roadmap = [], rafResize, offset;
    const particles = Array.from({ length: map ? 65 : night ? 84 : 48 }, () => [seed(), seed(), seed() * TAU2, 0.5 + seed() * 1.65, seed()]);
    function recalc() {
      win = Math.max(1, node.clientWidth);
      ht = Math.max(1, node.clientHeight);
      scale = Math.min(matchMedia("(pointer:coarse)").matches ? 1.25 : 1.6, devicePixelRatio || 1);
      node.width = Math.round(win * scale);
      node.height = Math.round(ht * scale);
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      if (map) {
        dot = [...document.querySelectorAll(".plane")].find((b2) => b2.offsetWidth) || document.querySelector(".plane");
        roadmap = Array.from(dot.closest(".paper,.compactTree").querySelectorAll(".roads path")).map((el) => {
          const len = el.getTotalLength();
          const points = Array.from({ length: 37 }, (_, k) => el.getPointAtLength(k / 36 * len));
          return { points, col: el.getAttribute("stroke") };
        });
        const [a, b] = center(dot);
        route = win > 820 ? [[a - 80, b + 80], [0.35 * win, 0.42 * ht], [0.25 * win, 0.2 * ht], [0.06 * win, 0.35 * ht], [0.17 * win, 0.69 * ht], [0.48 * win, 0.78 * ht], [0.78 * win, 0.72 * ht], [0.92 * win, 0.44 * ht], [0.77 * win, 0.22 * ht], [0.55 * win, 0.15 * ht], [0.405 * win, b + 4], [a - 85, b + 30], [a, b]] : [[-40, 230], [win * 0.3, 160], [win * 0.7, 234], [win * 0.85, 170], [a - 40, b + 20], [a, b]];
      }
    }
    recalc();
    const observe = () => {
      cancelAnimationFrame(rafResize);
      rafResize = requestAnimationFrame(recalc);
    };
    const tree = document.querySelector(".tree .viewport");
    function draw(timestamp) {
      if (node._covered || document.hidden) return;
      if (t0 == null) t0 = timestamp;
      let t = Math.max(0, timestamp - t0 - skipTime) / 1e3;
      const anim = motion;
      if (!anim) t = 4.7;
      if (anim && t > 3 && timestamp - prev < 33) {
        raf = requestAnimationFrame(draw);
        return;
      }
      prev = timestamp;
      ctx.clearRect(0, 0, win, ht);
      const w = win, h = ht, L = Math.min(w / 1440, h / 850), r0 = Math.max(0.54, L);
      for (const [x, y, k, r, v] of particles) {
        const glow = (1 + Math.sin(t * (0.68 + v) + k)) * 0.5;
        const X = w * x + Math.sin(k + t * 0.29) * 14, Y = (h * y + h - t * (3 + v * 6) % h) % h;
        ctx.globalAlpha = (0.12 + 0.72 * glow) * (night ? 0.95 : 1);
        const rgb = night ? v < 0.45 ? "40,169,222" : "255,182,64" : v < 0.54 ? "255,255,255" : "255,202,44";
        haze(ctx, X, Y, r * 5 * r0, rgb, 0.54);
        ctx.beginPath();
        ctx.arc(X, Y, r * r0, 0, TAU2);
        ctx.fillStyle = "rgb(" + rgb + ")";
        ctx.fill();
        if (glow > 0.88 && r > 1.4) dazzle(ctx, X, Y, r * 2.8 * r0, (glow - 0.88) * 6, !night && v > 0.45);
      }
      ctx.globalAlpha = 1;
      if (map) {
        if (!dot?.isConnected || !dot.offsetWidth) {
          recalc();
          if (!dot) return;
        }
        const mat = dot.closest(".paper,.compactTree").querySelector(".roads")?.getScreenCTM();
        if (cinematic) prismMap(ctx, dot.parentElement.querySelector(".riders")?.getBoundingClientRect(), t, r0, back);
        if (mat && anim) roadmap.forEach(({ points, col }, k) => {
          const f = (t * 0.28 + k * 0.127) % 1 * 1.55;
          if (f > 1) return;
          const vertices = points.slice(Math.max(0, Math.floor(f * 36) - 6), Math.floor(f * 36) + 1).map((q) => [q.x * mat.a + mat.e, q.y * mat.d + mat.f]);
          const tip = vertices.at(-1);
          if (!tip || tip[1] < ht * 0.09 || tip[1] > ht * 0.905) return;
          ctx.globalAlpha = Math.sin(f * Math.PI);
          trail(ctx, vertices, "#ffffff", 2.2 * r0);
          haze(ctx, tip[0], tip[1], 8 * r0, "103,219,255", 0.86);
          dazzle(ctx, tip[0], tip[1], 4.7 * r0, Math.sin(f * Math.PI), false);
        });
        const [x, y] = center(dot), S = dot.getBoundingClientRect().width / (win > 820 ? 105 : 135);
        const duration = config.still || back ? 0 : win < 820 ? 1.65 : 2.8;
        if (!config.still && back && t < 0.78) {
          const pin = dot.closest(".paper,.compactTree").querySelector(".visited");
          if (pin) {
            const [a, b] = center(pin), p = 1 - (1 - t / 0.78) ** 2.25;
            const target = y < 0 ? [w * 0.45, ht * 0.13] : [x, y];
            const path = [[a, b], [(a + target[0]) / 2, (b + target[1]) / 2 - 100 * r0], target];
            const tail = Array.from({ length: 36 }, (_, j) => spline(path, Math.max(0, p - 0.52 + j * 0.52 / 35)));
            ctx.globalAlpha = 1 - 0.83 * p;
            trail(ctx, tail, "#f6b322", 5 * r0);
            trail(ctx, tail, "#fff", 2.1 * r0);
            dazzle(ctx, ...tail.at(-1), 11 * r0, 1 - p * 0.74, true);
          }
        }
        const home = [[x - 302 * S, y - 44 * S], [x - 249 * S, y - 6 * S], [x - 194 * S, y + 7 * S], [x - 180 * S, y - 23 * S], [x - 205 * S, y - 29 * S], [x - 215 * S, y + 1 * S], [x - 171 * S, y + 29 * S], [x - 107 * S, y + 23 * S], [x - 39 * S, y + 5 * S]];
        const trailpath = Array.from({ length: 96 }, (_, k) => spline(home, k / 95));
        if (t > duration - 0.4 && y > 0 && x > -5) {
          ctx.globalAlpha = Math.min(1, (t - duration + 0.4) * 2.5);
          ctx.lineDashOffset = -t * 9;
          trail(ctx, trailpath, cinematic ? "#ffda8f" : "#205ce5", Math.max(1.35, 1.9 * S), [3.3, 6.2]);
          ctx.globalAlpha = 1;
          [[-82, 15, 11], [94, -27, 9], [30, 45, 6], [-116, -17, 10], [60, 8, 8], [1, -53, 5]].forEach(([dx, dy, r], k) => dazzle(ctx, x + dx * S, y + dy * S, S * r * (0.84 + 0.28 * Math.sin(t * 2 + k)), 0.95, k < 3));
        }
        if (t < duration && anim) {
          const p = t / duration, u = 1 - Math.pow(1 - p, 1.31), to = spline(route, u), q = spline(route, u - 1e-3);
          const theta = Math.atan2(to[1] - q[1], to[0] - q[0]) + 0.56;
          const width = Math.max(53, 92 * L) * (1 + 0.45 * Math.sin(p * Math.PI));
          const pts = Array.from({ length: 46 }, (_, j) => spline(route, Math.max(0, u - 0.093 + j * 0.093 / 45)));
          ctx.globalAlpha = Math.min(1, 6 * p, 10 * (1 - p));
          trail(ctx, pts, "#2689ff55", 12 * r0);
          trail(ctx, pts, "#fff", 4.5 * r0);
          trail(ctx, pts.map(([x2, y2]) => [x2, y2 + 6 * r0]), "#ffca28", 2.7 * r0);
          for (let j = 1; j < 40; j += 6) {
            const [x2, y2] = pts[j];
            haze(ctx, x2, y2, 9 * r0, "255,255,255", 0.95);
          }
          ctx.save();
          ctx.translate(...to);
          ctx.rotate(theta);
          if (plane.naturalWidth) ctx.drawImage(plane, -width / 2, -width * 0.34, width, width * 0.68);
          ctx.restore();
          dot.style.opacity = String(Math.max(0, (p - 0.94) / 0.06));
        } else dot.style.opacity = "1";
      } else if (cinematic) {
        prismScene(ctx, w, h, t, r0, lensBox(document.querySelector(".ambience.dark .backdrop img")), art, from);
      } else if (album) {
        const wave = Array.from({ length: 122 }, (_, q) => [w * q / 121, h * (w > h ? 0.54 + 0.18 * Math.sin(q * 0.05) : 0.415 + 0.11 * Math.sin(q * 0.05))]);
        ctx.lineDashOffset = -t * 17;
        trail(ctx, wave, "#256ecb68", 2.5 * r0, [5, 10]);
        if (w > 820 && w > h) {
          const x = w * 0.912, y = h * 0.283;
          const span = w * 0.176;
          const orbit = [[x - span, y + 6 * L], [x - span * 0.85, y - 5 * L], [x - span * 0.62, y + 8 * L], [x - span * 0.53, y - 5 * L], [x - span * 0.58, y - 20 * L], [x - span * 0.66, y - 6 * L], [x - span * 0.48, y + 14 * L], [x - span * 0.25, y + 10 * L], [x - 14 * L, y + 2 * L]];
          const list = Array.from({ length: 86 }, (_, j) => spline(orbit, j / 85));
          ctx.lineDashOffset = -t * 12;
          trail(ctx, list, "#1450d2", 1.65 * L, [4, 6]);
          if (plane.naturalWidth) {
            ctx.save();
            ctx.translate(x, y + Math.sin(t * 1.77) * 5 * L);
            ctx.rotate(0.075 + Math.sin(t * 1.4) * 0.06);
            ctx.drawImage(plane, -35 * L, -28 * L, 77 * L, 51 * L);
            ctx.restore();
          }
          dazzle(ctx, x - 52 * L, y - 17 * L, 7 * L, 0.76 + 0.14 * Math.cos(t * 2), true);
        }
      } else if (n === 1 && i === 0) {
        const X = w * (w < 820 ? 0.52 : 0.74), Y = ht * (w < 820 ? 0.64 : 0.52), R = Math.min(w * 0.2, h * 0.25);
        for (let j = 0; j < 3; j++) {
          const a = t * (0.28 + 0.07 * j) + j * TAU2 / 3, curve = Array.from({ length: 76 }, (_, k) => {
            const theta = a - 1.45 + k * 1.45 / 75;
            return [X + R * (0.86 + j * 0.17) * Math.cos(theta), Y + R * (0.86 + j * 0.17) * Math.sin(theta)];
          });
          trail(ctx, curve, "#fffb", r0 * 1.55);
          dazzle(ctx, ...curve.at(-1), r0 * 6, 0.8, j % 2 === 0);
        }
      } else if (night) {
        const sig = n === 23 ? "32,150,190" : n === 4 || n === 5 ? "227,147,53" : "35,162,210";
        for (let j = 0; j < 13; j++) {
          const pts = Array.from({ length: 74 }, (_, u) => {
            const x = u / 73;
            return [x * w, h * (0.8 + j * 0.012 + (0.047 + j * 14e-4) * Math.sin(x * 6.6 + t * 0.34 + j * 0.13) - 0.13 * x)];
          });
          trail(ctx, pts, "rgba(" + sig + ",.115)", 1.05 * r0);
          const g = pts[Math.floor((t * 8 + 16 * j) % 73)];
          haze(ctx, g[0], g[1], 6 * r0, sig, 0.68);
        }
      }
      if (anim && from && t < 0.74 && !cinematic) {
        const p = t / 0.74, X = mix(from.x, w * 0.5, p), Y = mix(from.y, h * 0.5, p);
        const rnd = seeded(424);
        for (let z = 0; z < 92; z++) {
          const a = rnd() * TAU2, lon = (0.28 + 0.95 * rnd()) * w * Math.pow(p, 1.5), dx = Math.cos(a) * lon, dy = Math.sin(a) * lon;
          ctx.globalAlpha = Math.sin(p * Math.PI) * (0.17 + rnd() * 0.59);
          ray(ctx, X + dx * 0.46, Y + dy * 0.46, X + dx, Y + dy, z % 4 ? "#fff" : "#f6cd3e", r0 * (0.7 + rnd() * 2.5));
        }
        ctx.globalAlpha = 1;
        haze(ctx, X, Y, Math.max(w * 0.19, 20), "255,255,255", 0.64 * (1 - p));
      }
      frame++;
      if (anim) raf = requestAnimationFrame(draw);
    }
    const watcher = map ? new MutationObserver(observe) : null;
    if (watcher && tree) watcher.observe(tree, { childList: true, subtree: true });
    window.addEventListener("resize", observe);
    const resume = () => {
      cancelAnimationFrame(raf);
      draw(performance.now());
    };
    node._resumeLight = resume;
    node.hold = (flag) => {
      if (flag === !!node._covered) return;
      node._covered = flag;
      if (flag) {
        holdAt = performance.now();
        cancelAnimationFrame(raf);
      } else {
        skipTime += performance.now() - holdAt;
        resume();
      }
    };
    document.addEventListener("visibilitychange", resume);
    draw(performance.now());
    return () => {
      delete node._resumeLight;
      document.removeEventListener("visibilitychange", resume);
      watcher?.disconnect();
      cancelAnimationFrame(raf);
      cancelAnimationFrame(rafResize);
      window.removeEventListener("resize", observe);
      if (dot) dot.style.opacity = "1";
    };
  }
  return __toCommonJS(gallery_entry_exports);
})();
