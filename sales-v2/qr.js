/* =========================================================================
   YMBike 판매상담 V2 · qr.js (순수 로컬 QR 코드 생성기 · 외부 라이브러리/네트워크 0)
   - 바이트 모드(UTF-8) · 오류정정 레벨 M · 버전 1~20 자동 선택 · 마스크 8종 페널티 최소 선택
   - 사용: YMBikeQR.toSvg("텍스트", { px: 300, margin: 4 }) → SVG 문자열
           YMBikeQR.encode("텍스트") → { version, size, mask, modules }
   ========================================================================= */
(function () {
  "use strict";

  /* 오류정정 레벨 M — 버전별 [블록 수, 전체 코드워드, 데이터 코드워드] 블록 규격 */
  var EC_BLOCKS_M = {
    1: [[1, 26, 16]], 2: [[1, 44, 28]], 3: [[1, 70, 44]], 4: [[2, 50, 32]],
    5: [[2, 67, 43]], 6: [[4, 43, 27]], 7: [[4, 49, 31]],
    8: [[2, 60, 38], [2, 61, 39]], 9: [[3, 58, 36], [2, 59, 37]],
    10: [[4, 69, 43], [1, 70, 44]], 11: [[1, 80, 50], [4, 81, 51]],
    12: [[6, 58, 36], [2, 59, 37]], 13: [[8, 59, 37], [1, 60, 38]],
    14: [[4, 64, 40], [5, 65, 41]], 15: [[5, 65, 41], [5, 66, 42]],
    16: [[7, 73, 45], [3, 74, 46]], 17: [[10, 74, 46], [1, 75, 47]],
    18: [[9, 69, 43], [4, 70, 44]], 19: [[3, 70, 44], [11, 71, 45]],
    20: [[3, 67, 41], [13, 68, 42]]
  };
  var ALIGN_POS = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
    11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62], 14: [6, 26, 46, 66],
    15: [6, 26, 48, 70], 16: [6, 26, 50, 74], 17: [6, 30, 54, 78],
    18: [6, 30, 56, 82], 19: [6, 30, 58, 86], 20: [6, 34, 62, 90]
  };
  var MAX_VERSION = 20;
  var EC_LEVEL_M_BITS = 0; /* L=01 · M=00 · Q=11 · H=10 */

  /* ── GF(256) · 리드솔로몬 ── */
  var EXP = new Array(256), LOG = new Array(256);
  (function () {
    var x = 1;
    for (var i = 0; i < 255; i++) {
      EXP[i] = x;
      LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11D;
    }
    EXP[255] = EXP[0];
  })();
  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return EXP[(LOG[a] + LOG[b]) % 255];
  }
  function rsGeneratorPoly(degree) {
    var poly = [1];
    for (var i = 0; i < degree; i++) {
      var next = new Array(poly.length + 1);
      for (var k = 0; k < next.length; k++) next[k] = 0;
      for (var j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], EXP[i]);
      }
      poly = next;
    }
    return poly;
  }
  function rsRemainder(data, degree) {
    var gen = rsGeneratorPoly(degree);
    var res = new Array(data.length + degree);
    var i;
    for (i = 0; i < data.length; i++) res[i] = data[i];
    for (i = data.length; i < res.length; i++) res[i] = 0;
    for (i = 0; i < data.length; i++) {
      var coef = res[i];
      if (coef === 0) continue;
      for (var j = 0; j < gen.length; j++) res[i + j] ^= gfMul(gen[j], coef);
    }
    return res.slice(data.length);
  }

  /* ── BCH (포맷·버전 정보) ── */
  function bchDigit(v) {
    var d = 0;
    while (v !== 0) { d++; v >>>= 1; }
    return d;
  }
  var G15 = 0x537, G15_MASK = 0x5412, G18 = 0x1F25;
  function bchTypeInfo(data) {
    var d = data << 10;
    while (bchDigit(d) - bchDigit(G15) >= 0) d ^= (G15 << (bchDigit(d) - bchDigit(G15)));
    return ((data << 10) | d) ^ G15_MASK;
  }
  function bchTypeNumber(version) {
    var d = version << 12;
    while (bchDigit(d) - bchDigit(G18) >= 0) d ^= (G18 << (bchDigit(d) - bchDigit(G18)));
    return (version << 12) | d;
  }

  /* ── UTF-8 바이트 ── */
  function utf8Bytes(text) {
    var s = String(text == null ? "" : text);
    var out = [];
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c >= 0xD800 && c <= 0xDBFF && i + 1 < s.length) {
        var c2 = s.charCodeAt(i + 1);
        if (c2 >= 0xDC00 && c2 <= 0xDFFF) {
          c = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
          i++;
        }
      }
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 0x3F));
      else if (c < 0x10000) out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F));
      else out.push(0xF0 | (c >> 18), 0x80 | ((c >> 12) & 0x3F), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F));
    }
    return out;
  }
  function dataCodewordsFor(v) {
    var blocks = EC_BLOCKS_M[v], n = 0;
    for (var i = 0; i < blocks.length; i++) n += blocks[i][0] * blocks[i][2];
    return n;
  }
  function pickVersion(byteLen) {
    for (var v = 1; v <= MAX_VERSION; v++) {
      var ccBits = v < 10 ? 8 : 16;
      var capBits = dataCodewordsFor(v) * 8;
      if (capBits >= 4 + ccBits + byteLen * 8) return v;
    }
    return null;
  }

  /* ── 데이터 비트 스트림 → 데이터 코드워드 ── */
  function buildDataCodewords(bytes, version) {
    var dataCw = dataCodewordsFor(version);
    var bits = [];
    function pushBits(val, len) {
      for (var i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
    }
    pushBits(4, 4); /* 바이트 모드 0100 */
    pushBits(bytes.length, version < 10 ? 8 : 16);
    for (var i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);
    var capBits = dataCw * 8;
    var term = Math.min(4, capBits - bits.length);
    for (var t = 0; t < term; t++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);
    var out = [];
    for (var p = 0; p < bits.length; p += 8) {
      var b = 0;
      for (var k = 0; k < 8; k++) b = (b << 1) | bits[p + k];
      out.push(b);
    }
    var pad = [0xEC, 0x11], pi = 0;
    while (out.length < dataCw) { out.push(pad[pi]); pi = 1 - pi; }
    return out;
  }

  /* ── 블록 분할 · ECC 계산 · 인터리브 ── */
  function interleave(dataCw, version) {
    var spec = EC_BLOCKS_M[version];
    var blocks = [], offset = 0, i, k;
    for (i = 0; i < spec.length; i++) {
      var num = spec[i][0], total = spec[i][1], dcw = spec[i][2], ecw = total - dcw;
      for (k = 0; k < num; k++) {
        var data = dataCw.slice(offset, offset + dcw);
        offset += dcw;
        blocks.push({ data: data, ecc: rsRemainder(data, ecw) });
      }
    }
    var maxData = 0, maxEcc = 0;
    for (i = 0; i < blocks.length; i++) {
      maxData = Math.max(maxData, blocks[i].data.length);
      maxEcc = Math.max(maxEcc, blocks[i].ecc.length);
    }
    var result = [];
    for (i = 0; i < maxData; i++) for (k = 0; k < blocks.length; k++) if (i < blocks[k].data.length) result.push(blocks[k].data[i]);
    for (i = 0; i < maxEcc; i++) for (k = 0; k < blocks.length; k++) if (i < blocks[k].ecc.length) result.push(blocks[k].ecc[i]);
    return result;
  }

  /* ── 행렬 구성 ── */
  function buildMatrix(version, codewords) {
    var size = version * 4 + 17;
    var modules = [];
    var r, c;
    for (r = 0; r < size; r++) {
      modules.push([]);
      for (c = 0; c < size; c++) modules[r].push(null);
    }
    function setFunc(row, col, dark) {
      if (row < 0 || row >= size || col < 0 || col >= size) return;
      modules[row][col] = dark ? 1 : 0;
    }
    /* 파인더 패턴 + 분리자 */
    function probe(row, col) {
      for (var rr = -1; rr <= 7; rr++) {
        for (var cc = -1; cc <= 7; cc++) {
          var dark = (rr >= 0 && rr <= 6 && (cc === 0 || cc === 6)) ||
                     (cc >= 0 && cc <= 6 && (rr === 0 || rr === 6)) ||
                     (rr >= 2 && rr <= 4 && cc >= 2 && cc <= 4);
          setFunc(row + rr, col + cc, dark);
        }
      }
    }
    probe(0, 0); probe(0, size - 7); probe(size - 7, 0);
    /* 타이밍 패턴 */
    for (var i = 8; i < size - 8; i++) {
      if (modules[6][i] === null) modules[6][i] = i % 2 === 0 ? 1 : 0;
      if (modules[i][6] === null) modules[i][6] = i % 2 === 0 ? 1 : 0;
    }
    /* 정렬 패턴 */
    var pos = ALIGN_POS[version] || [];
    for (var a = 0; a < pos.length; a++) {
      for (var b = 0; b < pos.length; b++) {
        var ar = pos[a], ac = pos[b];
        if ((ar === 6 && ac === 6) || (ar === 6 && ac === size - 7) || (ar === size - 7 && ac === 6)) continue;
        for (var dr = -2; dr <= 2; dr++) {
          for (var dc = -2; dc <= 2; dc++) {
            var on = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
            modules[ar + dr][ac + dc] = on ? 1 : 0;
          }
        }
      }
    }
    /* 버전 정보 (v≥7) */
    if (version >= 7) {
      var vbits = bchTypeNumber(version);
      for (var vi = 0; vi < 18; vi++) {
        var vdark = ((vbits >> vi) & 1) === 1 ? 1 : 0;
        var vr = Math.floor(vi / 3), vc = size - 11 + (vi % 3);
        modules[vr][vc] = vdark;
        modules[vc][vr] = vdark;
      }
    }
    /* 포맷 정보 자리 미리 비워 두기 (0으로 예약) */
    for (var fi = 0; fi < 15; fi++) {
      if (fi < 6) modules[fi][8] = 0;
      else if (fi < 8) modules[fi + 1][8] = 0;
      else modules[size - 15 + fi][8] = 0;
      if (fi < 8) modules[8][size - 1 - fi] = 0;
      else if (fi < 9) modules[8][15 - fi] = 0;
      else modules[8][15 - fi - 1] = 0;
    }
    modules[size - 8][8] = 1; /* 다크 모듈 */

    /* 기능 패턴 위치 기록 — 마스크는 데이터 모듈에만 적용한다 */
    var func = [];
    for (r = 0; r < size; r++) {
      func.push([]);
      for (c = 0; c < size; c++) func[r].push(modules[r][c] !== null);
    }

    /* 데이터 배치 (마스크 적용 전 원본) */
    var totalBits = codewords.length * 8;
    var bitIdx = 0, inc = -1, row = size - 1;
    function rawBitAt(idx) { return idx < totalBits ? ((codewords[idx >> 3] >> (7 - (idx & 7))) & 1) : 0; }
    for (var col = size - 1; col > 0; col -= 2) {
      if (col === 6) col--;
      while (true) {
        for (var cc2 = 0; cc2 < 2; cc2++) {
          var ccol = col - cc2;
          if (modules[row][ccol] === null) {
            modules[row][ccol] = rawBitAt(bitIdx);
            bitIdx++;
          }
        }
        row += inc;
        if (row < 0 || row >= size) { row -= inc; inc = -inc; break; }
      }
    }
    return { modules: modules, func: func };
  }

  function maskFn(pattern, r, c) {
    switch (pattern) {
      case 0: return (r + c) % 2 === 0;
      case 1: return r % 2 === 0;
      case 2: return c % 3 === 0;
      case 3: return (r + c) % 3 === 0;
      case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
      case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
      case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
      case 7: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
      default: return false;
    }
  }
  function applyMask(base, func, pattern) {
    var size = base.length;
    var out = [];
    for (var r = 0; r < size; r++) {
      out.push(base[r].slice());
      for (var c = 0; c < size; c++) {
        if (!func[r][c] && maskFn(pattern, r, c)) out[r][c] ^= 1;
      }
    }
    return out;
  }
  function writeFormatInfo(modules, mask) {
    var size = modules.length;
    var data = (EC_LEVEL_M_BITS << 3) | mask;
    var bits = bchTypeInfo(data);
    var i;
    for (i = 0; i < 15; i++) {
      var mod = ((bits >> i) & 1) === 1 ? 1 : 0;
      if (i < 6) modules[i][8] = mod;
      else if (i < 8) modules[i + 1][8] = mod;
      else modules[size - 15 + i][8] = mod;
    }
    for (i = 0; i < 15; i++) {
      var mod2 = ((bits >> i) & 1) === 1 ? 1 : 0;
      if (i < 8) modules[8][size - 1 - i] = mod2;
      else if (i < 9) modules[8][15 - i] = mod2;
      else modules[8][15 - i - 1] = mod2;
    }
    modules[size - 8][8] = 1;
  }
  function penalty(modules) {
    var size = modules.length, N1 = 3, N2 = 3, N3 = 40, N4 = 10;
    var score = 0, r, c, run, i;
    /* 규칙 1: 가로/세로 5칸 이상 같은 색 */
    for (r = 0; r < size; r++) {
      run = 1;
      for (c = 1; c < size; c++) {
        if (modules[r][c] === modules[r][c - 1]) run++;
        else { if (run >= 5) score += N1 + (run - 5); run = 1; }
      }
      if (run >= 5) score += N1 + (run - 5);
    }
    for (c = 0; c < size; c++) {
      run = 1;
      for (r = 1; r < size; r++) {
        if (modules[r][c] === modules[r - 1][c]) run++;
        else { if (run >= 5) score += N1 + (run - 5); run = 1; }
      }
      if (run >= 5) score += N1 + (run - 5);
    }
    /* 규칙 2: 2×2 같은 색 블록 */
    for (r = 0; r < size - 1; r++) {
      for (c = 0; c < size - 1; c++) {
        var v = modules[r][c];
        if (v === modules[r][c + 1] && v === modules[r + 1][c] && v === modules[r + 1][c + 1]) score += N2;
      }
    }
    /* 규칙 3: 파인더 유사 패턴 */
    var P1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0];
    var P2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
    function matches(get, start) {
      var ok1 = true, ok2 = true;
      for (var k = 0; k < 11; k++) {
        if (get(start + k) !== P1[k]) ok1 = false;
        if (get(start + k) !== P2[k]) ok2 = false;
      }
      return ok1 || ok2;
    }
    for (r = 0; r < size; r++) {
      for (c = 0; c <= size - 11; c++) {
        if (matches(function (x) { return modules[r][x]; }, c)) score += N3;
      }
    }
    for (c = 0; c < size; c++) {
      for (r = 0; r <= size - 11; r++) {
        if (matches(function (x) { return modules[x][c]; }, r)) score += N3;
      }
    }
    /* 규칙 4: 어두운 모듈 비율 */
    var dark = 0;
    for (r = 0; r < size; r++) for (c = 0; c < size; c++) dark += modules[r][c] ? 1 : 0;
    var ratio = dark * 100 / (size * size);
    var k = Math.floor(Math.abs(ratio - 50) / 5);
    score += k * N4;
    return score;
  }

  function encode(text) {
    var bytes = utf8Bytes(text);
    var version = pickVersion(bytes.length);
    if (!version) throw new Error("QR 데이터가 너무 깁니다 (최대 " + (dataCodewordsFor(MAX_VERSION) - 3) + "바이트)");
    var dataCw = buildDataCodewords(bytes, version);
    var codewords = interleave(dataCw, version);
    var built = buildMatrix(version, codewords);
    var base = built.modules, func = built.func;
    var best = null, bestScore = Infinity, bestMask = 0;
    for (var m = 0; m < 8; m++) {
      var candidate = applyMask(base, func, m);
      writeFormatInfo(candidate, m);
      var p = penalty(candidate);
      if (p < bestScore) { bestScore = p; best = candidate; bestMask = m; }
    }
    var size = best.length;
    var modules = [];
    for (var r = 0; r < size; r++) {
      modules.push(best[r].map(function (v) { return !!v; }));
    }
    return { version: version, size: size, mask: bestMask, penalty: bestScore, modules: modules };
  }

  function toSvg(text, opts) {
    opts = opts || {};
    var qr = (typeof text === "object" && text && text.modules) ? text : encode(text);
    var margin = opts.margin == null ? 4 : opts.margin;
    var px = opts.px || 300;
    var n = qr.size + margin * 2;
    var d = "";
    for (var r = 0; r < qr.size; r++) {
      for (var c = 0; c < qr.size; c++) {
        if (qr.modules[r][c]) d += "M" + (c + margin) + " " + (r + margin) + "h1v1h-1z";
      }
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + n + ' ' + n + '" width="' + px + '" height="' + px +
      '" role="img" aria-label="QR 코드" shape-rendering="crispEdges">' +
      '<rect width="' + n + '" height="' + n + '" fill="#ffffff"/>' +
      '<path d="' + d + '" fill="#000000"/></svg>';
  }

  window.YMBikeQR = { encode: encode, toSvg: toSvg };
})();
