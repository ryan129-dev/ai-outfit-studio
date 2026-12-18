(() => {
  const root = document.getElementById('yi-local'),
    $ = (q) => root.querySelector(q),
    stage = $('#yi-stage');
  const art = {
    heart:
      '<path d="M20.8 4.7a5.4 5.4 0 0 0-7.7 0L12 5.8l-1.1-1.1a5.45 5.45 0 0 0-7.7 7.7L12 21l8.8-8.6a5.4 5.4 0 0 0 0-7.7Z"/>',
    arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    back: '<path d="M20 12H4l6-6m-6 6 6 6"/>',
    left: '<path d="m15 5-7 7 7 7"/>',
    right: '<path d="m9 5 7 7-7 7"/>',
    check: '<path stroke-width="2.6" d="m5 12 4 4L19 6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    expand: '<path d="M14 4h6v6M10 20H4v-6M20 4l-6 6M4 20l6-6"/>',
    camera:
      '<path d="M3 7h4l2-3h6l2 3h4a1 1 0 0 1 1 1v11H2V8a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13" r="3.6"/>',
    lock: '<rect x="5" y="10" width="14" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
    auto: '<path d="M4 8h16l-4-4M20 16H4l4 4"/>',
    edit: '<path d="M3 6h5m4 0h9M3 12h12m4 0h2M3 18h3m4 0h11"/><circle cx="10" cy="6" r="2"/><circle cx="17" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
    spark:
      '<path d="M9.5 4C11 11 12 12 18 13c-6 1.5-7 2.5-8.5 9C8 15.5 7 14.5 1 13c6-1.4 7-2.5 8.5-9Z"/><path d="M18 1v7M14.5 4.5h7"/>',
    image:
      '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="1.5"/><path d="m4 18 5-5 3 3 4-5 5 6"/>',
    box: '<path d="m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M7 5l10 5"/>',
    shield:
      '<path d="M12 2a21 21 0 0 0 9 4v5c0 5-4.5 9-9 11-4.5-2-9-6-9-11V6a21 21 0 0 0 9-4Z"/><path d="m8 12 3 3 5-6"/>',
    person: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-2c0-3.3 3.6-5 8-5s8 1.7 8 5v2"/>',
    book: '<path d="M6 4h12v17l-6-4-6 4Z"/>',
    clothes: '<path d="m8 3-6 4 3 5 2-1v10h10V11l2 1 3-5-6-4a4 4 0 0 1-8 0Z"/>',
    wand: '<path d="M3 18 16 5l3 3L6 21l-3-3Zm9-9 3 3M6 2v5M3.5 4.5h5M19 14v6m-3-3h6"/>',
  };
  const icon = (key, size = 16, filled = false) =>
    '<svg width="' +
    size +
    '" height="' +
    size +
    '" viewBox="0 0 24 24" fill="' +
    (filled ? 'currentColor' : 'none') +
    '" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    art[key] +
    '</svg>';
  const esc = (s) =>
    String(s)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;');
  const btn = (action, label, cls = '', aria = '', opts = '') =>
    '<button type="button" data-do="' +
    action +
    '" class="cursor-interaction ' +
    cls +
    '" ' +
    (aria ? 'aria-label="' + esc(aria) + '"' : '') +
    ' ' +
    opts +
    '>' +
    label +
    '</button>';
  const image = (src, name, cls = '') =>
    '<img draggable="false" decoding="async" class="' +
    cls +
    '" alt="' +
    esc(name) +
    '" src="' +
    esc(src) +
    '">';
  const pressed = (b) => 'aria-pressed="' + !!b + '"';
  const pad = (n) => String(n).padStart(2, '0');
  const check = '<span class="check">' + icon('check', 13) + '</span>';
  const family = ['全部', '日常', '优雅', '秋冬', '收藏'];
  const groups = ['姿势', '场景', '摄影风格', '构图'];
  const choices = [
    ['自然站立', '回头看镜头', '倚窗站立', '正面站立', '抬手侧身', '低头侧身', '侧身回眸', '慢步向前'],
    [
      '落地窗边',
      '暖色室内',
      '夜色街头',
      '绿荫树下',
      '庭院回廊',
      '暖色影棚',
      '旧城书店',
      '初雪街角',
      '城市街头',
    ],
    ['自然随拍', '柔光写真', '夜景人像', '复古胶片', '时装画报'],
    ['全身', '大半身', '半身'],
  ];
  const altDefaults = {
    3: ['慢步向前', '旧城书店', '复古胶片', '全身'],
    5: ['自然站立', '初雪街角', '柔光写真', '全身'],
    6: ['回头看镜头', '暖色影棚', '时装画报', '全身'],
    8: ['正面站立', '城市街头', '复古胶片', '全身'],
    10: ['慢步向前', '初雪街角', '自然随拍', '全身'],
  };
  const colors = [
    '#d0ced0',
    '#d5d4d6',
    '#c7bbaf',
    '#e9e1d4',
    '#eedfce',
    '#ebddcb',
    '#b9b2a7',
    '#eee0cd',
    '#e3d9ca',
    '#e2dacc',
    '#e6ddcd',
    '#eddfd1',
  ];
  const panel = $('#panel'),
    msg = $('#yi-msg'),
    accountLabel = $('#account-label');
  let items = [],
    people = [],
    photos = [],
    tasks = [],
    account = {},
    timer,
    submitted = false,
    refreshTimer,
    authTimer;
  const modeNames = { photo: '新拍写真', replace: '原图换装', views: '三视图' };
  const state = {
    page: 'desk',
    tab: 0,
    offset: 0,
    workOffset: 0,
    query: '',
    look: '',
    model: '',
    pinned: false,
    custom: false,
    params: null,
    notes: '',
    mode: 'photo',
    photo: null,
    back: 'desk',
    workTab: '全部',
    multi: false,
    batch: [],
  };
  const one = (arr, id) => arr.find((o) => o.id === id);
  const garment = () => one(items, state.look);
  const person = () => one(people, state.model);
  const go = (act, label, cls = '', extra = '') => btn(act, label, 'act go ' + cls, '', extra);
  const imageFor = (obj, small = false) =>
    image(obj.src || obj.url + (small ? '?thumb=1' : ''), obj.name || obj.title);
  const refs = (o) =>
    [
      ...new Set([
        ...photos.filter((p) => p.requestId && p.garmentId === o.id).map((p) => p.id),
        ...o.samples.map((s) => s.url.split('/').pop()),
        ...photos.filter((p) => !p.requestId && p.garmentId === o.id).map((p) => p.id),
      ]),
    ]
      .map((id) => one(photos, id))
      .filter(Boolean);
  const activeJobs = () => tasks.filter((t) => ['running', 'queued'].includes(t.status));
  const labelMap = {
    queued: '排队中',
    running: '试穿中',
    succeeded: '已完成',
    cancelled: '已取消',
    failed: '未完成',
    unknown: '待核对',
  };
  const storageKey = 'yijian.studio.v3';
  function storeChoice() {
    try {
      localStorage.setItem(
        storageKey,
        JSON.stringify({ look: state.look, model: state.model, pinned: state.pinned }),
      );
    } catch {}
  }
  function toast(text) {
    clearTimeout(timer);
    msg.hidden = false;
    msg.textContent = text;
    timer = setTimeout(() => (msg.hidden = true), 3500);
  }
  async function api(url, payload) {
    const res = await fetch(
      '/api/' + url,
      payload === undefined
        ? {}
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          },
    );
    const data = await res.json();
    if (!res.ok)
      throw Object.assign(new Error(data.error || '请求未完成'), {
        status: res.status,
        outcome: data.outcome,
      });
    return data;
  }
  function safeError(e) {
    return e.status ? e.message : '无法连接衣见，请检查本机服务后刷新。';
  }
  async function readCatalog() {
    const data = await api('catalog');
    items = data.items;
    people = data.people;
    choices[2] = [...new Set([...choices[2], ...data.styles])];
    if (!garment()) state.look = items[0]?.id || '';
    if (!person()) {
      state.model = people[0]?.id || '';
      state.pinned = false;
    }
  }
  async function readPhotos() {
    const data = await api('library');
    photos = data.items;
    for (const item of items)
      for (const s of item.samples) {
        const p = photos.find((p) => p.url === s.url);
        if (p && !p.garmentId)
          Object.assign(p, {
            personId: s.modelId,
            garmentId: item.id,
            params: s.params,
            title: s.title,
          });
      }
  }
  function recommended() {
    const g = garment(),
      matches = refs(g);
    const photo = matches.find((p) => p.personId === state.model && p.params?.length === 4);
    return (
      photo?.params ||
      matches.find((p) => p.params?.length === 4)?.params ||
      altDefaults[items.indexOf(g)] || [
        '自然站立',
        g.group === '秋冬' ? '初雪街角' : '落地窗边',
        '自然手机感',
        '全身',
      ]
    ).slice();
  }
  function pick(id) {
    state.look = id;
    if (!state.pinned) {
      const p = refs(garment()).find((p) => one(people, p.personId));
      const recommendedModel = garment().starter && people.length
        ? people[items.indexOf(garment()) % people.length]
        : null;
      state.model = p?.personId || recommendedModel?.id || person()?.id || people[0]?.id || '';
    }
    if (!state.custom || !state.params) {
      state.params = recommended();
      state.notes = '';
    }
    if (person()?.textOnly && state.mode === 'replace') state.mode = 'photo';
    storeChoice();
  }
  function selectModel(id) {
    state.model = id;
    state.pinned = true;
    if (person()?.textOnly && state.mode === 'replace') state.mode = 'photo';
    if (garment() && (!state.custom || !state.params)) state.params = recommended();
    storeChoice();
  }
  function avatar(p) {
    if (p.textOnly && !p.src)
      return '<span class="avatar initials">' + esc(Array.from(p.name)[0] || '人') + '</span>';
    const positions = [
      [57, 52, 245],
      [52, 43, 250],
      [43, 32, 149],
      [47, 55, 245],
      [54, 46, 245],
    ];
    const pos = positions[Number(p.id.match(/^local-model-(\d)$/)?.[1]) - 1];
    return `<span class="avatar" style="${pos ? '--x:' + pos[0] + '%;--top:' + pos[1] + '%;--s:' + pos[2] + '%' : ''}">${image(p.src, p.name, pos ? '' : 'mine')}</span>`;
  }
  const title = (text, action = '', sub = '') =>
    `<div class="row head"><div><h1>${esc(text)}</h1>${sub ? '<p class="muted">' + esc(sub) + '</p>' : ''}</div>${action}</div>`;
  const back = (to = 'desk', text = '返回试穿台') =>
    `<div class="row dhead">${btn(to, icon('back') + text, 'plain')}</div>`;
  function pane(obj, label, action, selected = false, mat = '') {
    return btn(
      action,
      imageFor(obj, true) +
        `<span class="caption">${selected ? '<span class="mark">' + icon('check', 12) + '</span>' : ''}${esc(label)}<span class="expand">${icon('expand', 14)}</span></span>`,
      'focus ' + (obj.kind ? 'garment' : ''),
      '查看' + label,
      mat ? 'style="--mat:' + mat + '"' : '',
    );
  }
  function spread(o, m) {
    const examples = refs(o),
      pair = examples.slice(0, 2);
    const chosen = examples.find((p) => p.personId === m.id);
    if (chosen && !pair.includes(chosen)) pair[0] = chosen;
    const flat = pane(o, '整套平铺', 'flat', false, colors[items.indexOf(o)] || '#e5e0da');
    const same = pair.length > 1 && pair[0].personId === pair[1].personId;
    const sample = (p) =>
      pane(
        p,
        (same ? p.title : one(people, p.personId)?.name || '搭配') + ' · 样片',
        'photo:' + p.id,
        m.id === p.personId && (!same || state.params[1] === p.params?.[1]),
      );
    if (pair.length === 2)
      return `<div class="shelf trio">${sample(pair[0])}${flat}${sample(pair[1])}</div>`;
    if (pair.length) return `<div class="shelf duo">${sample(pair[0])}${flat}</div>`;
    if (m.textOnly)
      return `<div class="shelf duo starter">${flat}<div class="portrait-card">${avatar(m)}
    <h3>${esc(m.name)}</h3><p>${esc(m.text)}</p>${btn('models', '切换模特 ' + icon('right', 13), 'tip')}</div></div>`;
    return `<div class="shelf duo">${pane(m, m.name + ' · 模特参考', 'models', false, '#242325')}${flat}</div>`;
  }
  function controls(o, m) {
    const pinned = state.pinned;
    const faces = people.slice(0, 5);
    if (!faces.includes(m)) faces[4] = m;
    const scheme =
      state.mode === 'photo'
        ? state.params.slice(1)
        : [modeNames[state.mode], state.mode === 'replace' ? '保留人物与场景' : '正面 · 侧面 · 背面'];
    return `<div class="pan">
   <div class="heroTop"><div class="row"><h1>${esc(o.name)}</h1>
     ${btn('heart', icon('heart', 18, o.favorite), 'circle ' + (o.favorite ? 'liked' : ''), o.favorite ? '取消收藏' : '收藏这套穿搭', pressed(o.favorite))}</div>
    <div class="sub"><span class="palette">${o.tones.map((c) => '<i style="background:' + c + '"></i>').join('')}</span>${esc(o.sub || o.group)}</div>
   </div>
   <div class="pick"><div class="row"><div class="title">试穿模特<small>${esc(m.name)}</small></div>
    ${btn('pin', icon(pinned ? 'lock' : 'auto', 14) + (pinned ? '已固定' : '跟随穿搭'), 'tip ' + (pinned ? 'hot' : ''), pinned ? '取消固定模特' : '固定这位模特', pressed(pinned))}</div>
    <div class="faces">${faces.map((p) => btn('face:' + p.id, avatar(p) + (p === m ? check : ''), 'face', '选择模特' + p.name, pressed(p === m))).join('')}
    ${btn('upload:model', icon('plus', 20), 'face add', '导入自己的模特')}</div></div>
   <div class="scheme"><span class="title">${state.custom ? '自定义拍法' : '拍摄方案'}</span><span class="quick">${scheme.map((v) => '<b>' + esc(v) + '</b>').join('')}</span></div>
   <div class="controls wide">${btn('edit', icon('edit') + '用这套混搭', 'act')}${go('try', icon('spark', 18) + (state.multi ? '试穿 ' + state.batch.length + ' 套' : '一键试穿'))}</div>
  </div>`;
  }
  function pager(part, total, index, size) {
    const pages = Math.ceil(total / size);
    if (pages < 2) return '';
    return `<div class="pagers"><span class="num">${pad(index + 1)} / ${pad(pages)}</span>
    ${btn(part + ':' + ((index + pages - 1) % pages), icon('left', 14), 'circle', '上一页')}
    ${btn(part + ':' + ((index + 1) % pages), icon('right', 14), 'circle', '下一页')}</div>`;
  }
  function gallery() {
    const rows = items.filter(
      (o) =>
        (!state.tab || (state.tab === 4 ? o.favorite : o.group === family[state.tab])) &&
        state.query
          .trim()
          .toLowerCase()
          .split(/\s+/)
          .every((s) => (o.name + ' ' + o.sub + ' ' + o.text).toLowerCase().includes(s)),
    );
    if (state.offset * 6 >= rows.length) state.offset = 0;
    const tiles = rows
      .slice(state.offset * 6, state.offset * 6 + 6)
      .map((o) => {
        const n = refs(o).length,
          selected = state.multi ? state.batch.includes(o.id) : state.look === o.id;
        return btn(
          'wear:' + o.id,
          `<span class="photo">${imageFor(o)}${selected ? check : ''}${o.favorite ? '<span class="flag">' + icon('heart', 14, true) + '</span>' : ''}</span>
    <span class="row"><span class="ell">${esc(o.name)}</span>${n ? '<small>' + icon('image', 13) + n + '</small>' : ''}</span>`,
          'tile',
          o.name,
          pressed(selected),
        );
      })
      .join('');
    const filters = family
      .map((v, i) =>
        btn('cat:' + i, (i === 4 ? icon('heart', 13) : '') + v, '', v, pressed(state.tab === i)),
      )
      .join('');
    return `<section class="gallery"><div class="bar"><h2>穿搭图鉴<small>${pad(rows.length)}</small></h2><div class="filters">${filters}</div>
    <div class="tools">${btn('search', state.query ? '清除搜索' : '搜索', 'tip')}${btn('multi', state.multi ? '结束多选' : '多选', 'tip')}${btn('upload:garment', icon('plus', 15) + '导入', 'tip')}</div>
    ${pager('page', rows.length, state.offset, 6)}</div>
    ${state.multi ? '<p class="muted">可选 1 至 8 套，共用当前模特与拍摄设置。已选 ' + state.batch.length + ' 套。</p>' : ''}
    ${tiles ? '<div class="racks">' + tiles + '</div>' : '<div class="empty">暂无符合条件的穿搭。' + btn('all', '显示全部', 'act') + '</div>'}</section>`;
  }
  function desk() {
    const o = garment(),
      m = person();
    if (!o || !m) {
      const missing = !o
        ? ['clothes', '导入第一套穿搭', '选择一张服装平铺图或参考图，衣见会把它保存在本机衣橱。', 'garment', '导入穿搭']
        : ['person', '为这套穿搭添加模特', '上传有权使用的人像，或只填文字描述来创建一位虚构成年模特。', 'model', '添加模特'];
      const [symbol, heading, hint, kind, label] = missing;
      return `<section class="covercard welcome">
        <div class="emblem">${icon(symbol, 42)}</div>
        <h1>${heading}</h1><p class="explain">${hint}</p>
        <div class="controls">${go('upload:' + kind, icon('plus') + label)}</div>
      </section>`;
    }
    return `<div class="layout">${spread(o, m)}${controls(o, m)}</div>${gallery()}`;
  }
  function modelList() {
    const tiles = people
      .map(
        (p) => `<div>${btn(
          'choose:' + p.id,
          `<span class="photo">${avatar(p)}${p === person() ? check : ''}</span><span class="row"><span class="ell">${esc(p.name)}</span></span>`,
          'tile',
          '选择' + p.name + '并返回试穿台',
          pressed(p === person()),
        )}
    <div class="row"><span class="notes">${p.textOnly ? '文字模特' : '参考人像'}</span>${btn('manage:' + p.id, '编辑', 'tip')}</div></div>`,
      )
      .join('');
    return (
      title(
        '我的模特',
        btn('upload:model', icon('plus') + '添加模特', 'act'),
        '选定后会固定这位模特。文字模特按描述生成，头像仅作标识。',
      ) +
      '<div class="models">' +
      tiles +
      '</div>'
    );
  }
  function select(label, key, values, val) {
    return `<label class="field">${label}<select name="${key}">${values.map((opt) => '<option value="' + esc(opt) + '" ' + (opt === val ? 'selected' : '') + '>' + esc(opt) + '</option>').join('')}</select></label>`;
  }
  let editing;
  function editor() {
    const o = garment(),
      m = person(),
      d = editing;
    const modes = Object.keys(modeNames)
      .filter((k) => k !== 'replace' || !m.textOnly)
      .map((k) => btn('mode:' + k, modeNames[k], 'segment', '', pressed(k === d.mode)))
      .join('');
    return (
      back() +
      title('用这套混搭', d.mode === 'photo' ? btn('random', icon('auto') + '换一组', 'act') : '') +
      `<div class="mid"><span class="smallface">${avatar(m)}</span>${esc(m.name)}${icon('plus', 14)}<span class="mini">${imageFor(o)}</span>${esc(o.name)}</div>
    <div class="edit"><div class="option">${modes}</div>
     ${
       d.mode === 'photo'
         ? '<div class="adjust">' +
           groups.map((v, i) => select(v, 'p' + i, choices[i], d.params[i])).join('') +
           '</div>'
         : '<p class="mode-hint">' +
           (d.mode === 'replace'
             ? '保留模特参考图的动作、背景和取景，仅更换整套服装。'
             : '同一位模特的正面、侧面与背面，保持穿搭一致。') +
           '</p>'
     }
     <label class="field">补充要求<textarea name="extra" rows="2" maxlength="1500" placeholder="例如，抬手整理头发，看向窗外">${esc(d.notes)}</textarea></label></div>
    <div class="take"><div class="line"><h3>已带入的服装描述</h3>${btn('manage:' + o.id, '编辑服装', 'tip')}</div>
    <p class="explain">${esc(o.text || '使用整套服装参考图')}</p></div>
    <div class="row foot">${btn('reset', icon('back', 14) + '恢复推荐', 'plain')}<div class="form-actions">
    ${state.multi ? '' : btn('save', icon('book', 14) + '保存搭配', 'act')}${btn('apply', '应用搭配', 'act')}${go('start', icon('spark') + (state.multi ? '批量试穿' : '一键试穿'))}</div></div>`
    );
  }
  function readEdit() {
    if (editing.mode === 'photo') editing.params = groups.map((_, i) => $('[name="p' + i + '"]').value);
    editing.notes = $('[name="extra"]').value.trim();
  }
  function applyEdit() {
    readEdit();
    Object.assign(state, editing);
    state.custom =
      state.mode !== 'photo' || !!state.notes || recommended().some((x, i) => x !== state.params[i]);
  }
  function flat() {
    const o = garment();
    return (
      back() +
      `<div class="photo-main"><div class="big">${imageFor(o)}</div><div class="pan">
  <div class="row"><h1>${esc(o.name)}</h1>${btn('manage:' + o.id, '编辑服装', 'tip')}</div>
  <p class="explain">${esc(o.text || o.sub || '按平铺图试穿')}</p>
  <div class="controls">${btn('edit', icon('edit') + '用这套混搭', 'act')}${go('try', icon('spark') + '一键试穿')}</div></div></div>`
    );
  }

  function jobRows() {
    const rows =
      state.workTab === '任务'
        ? tasks
        : tasks.filter((j) => !['cancelled', 'succeeded'].includes(j.status)).slice(0, 4);
    if (!rows.length) return state.workTab === '任务' ? '<div class="empty">还没有试穿任务。</div>' : '';
    return rows
      .map(
        (j) => `<div class="job row"><div><strong>${esc(j.title)}</strong>
    <p class="muted">${esc(new Date(j.createdAt).toLocaleString())} · ${labelMap[j.status]}</p>
    ${j.error ? '<p class="error">' + esc(j.error) + '</p>' : ''}</div>
    ${j.status === 'queued' ? btn('cancel:' + j.id, '取消排队', 'act') : one(photos, j.resultId) ? btn('photo:' + j.resultId, '查看成片', 'act') : ''}
    </div>`,
      )
      .join('');
  }
  // Saved looks contain local IDs and shooting settings only. Never submit on restore.
  const draftKey = storageKey + '.drafts';
  function drafts() {
    try {
      const data = JSON.parse(localStorage.getItem(draftKey) || '[]');
      return data
        .filter(
          (d) =>
            d &&
            one(items, d.garmentId) &&
            one(people, d.personId) &&
            Object.hasOwn(modeNames, d.mode) &&
            Array.isArray(d.params) &&
            d.params.length === 4 &&
            d.params.every((x) => typeof x === 'string') &&
            typeof d.extra === 'string',
        )
        .slice(0, 12);
    } catch {
      return [];
    }
  }
  function saveDraft() {
    const draft = {
      garmentId: state.look,
      personId: state.model,
      mode: state.mode,
      params: state.params,
      extra: state.notes,
    };
    const other = drafts().filter((d) => JSON.stringify(d) !== JSON.stringify(draft));
    localStorage.setItem(draftKey, JSON.stringify([draft, ...other].slice(0, 12)));
    panel.close();
    toast('已保存到我的作品 · 搭配');
  }
  function savedLooks() {
    const rows = drafts();
    if (!rows.length)
      return '<div class="empty">还没有保存的搭配。在「用这套混搭」中可以先保存搭配，稍后再试穿。</div>';
    return (
      '<div class="wo">' +
      rows
        .map((d, i) => {
          const g = one(items, d.garmentId),
            p = one(people, d.personId);
          return (
            '<div>' +
            btn(
              'load:' + i,
              '<span class="pair">' +
                (p.textOnly && !p.src ? avatar(p) : imageFor(p)) +
                imageFor(g) +
                '</span><span class="row"><span class="ell">' +
                esc(g.name + ' × ' + p.name) +
                '</span></span>',
              'tile',
            ) +
            '<div class="row"><span class="notes">' +
            esc(d.mode === 'photo' ? d.params[1] : modeNames[d.mode]) +
            '</span>' +
            btn('unsave:' + i, '移除', 'tip') +
            '</div></div>'
          );
        })
        .join('') +
      '</div><p class="muted">本浏览器保留最近 12 套搭配。</p>'
    );
  }
  function works() {
    const filter = state.workTab;
    const rows = photos.filter(
      (p) => filter === '全部' || (filter === '收藏' ? p.favorite : filter === p.group),
    );
    if (state.workOffset * 12 >= rows.length) state.workOffset = 0;
    const tiles = rows
      .slice(state.workOffset * 12, state.workOffset * 12 + 12)
      .map((p) =>
        btn(
          'photo:' + p.id,
          `<span class="photo">${imageFor(p, true)}${p.favorite ? '<span class="flag">' + icon('heart', 14, true) + '</span>' : ''}</span>
    <span class="row"><span class="ell">${esc(p.title)}</span></span><span class="notes">${esc(p.group)}</span>`,
          'tile',
          '查看' + p.title,
        ),
      )
      .join('');
    const tabs = ['全部', '新成片', '收藏', '搭配', '任务']
      .map((t) => btn('worktab:' + t, t, '', t, pressed(filter === t)))
      .join('');
    return (
      title('我的作品', btn('desk', icon('plus') + '新试穿', 'act')) +
      `<div class="bar"><div class="filters">${tabs}</div>${pager('workpage', rows.length, state.workOffset, 12)}</div>
    <div id="yi-jobs">${jobRows()}</div>
    ${filter === '任务' ? '' : filter === '搭配' ? savedLooks() : tiles ? '<div class="racks works">' + tiles + '</div>' : '<div class="empty">还没有作品，完成试穿后会自动保存在这里。</div>'}`
    );
  }
  function photo() {
    const p = one(photos, state.photo);
    if (!p) return back() + '<div class="empty">作品已移走。</div>';
    const o = one(items, p.garmentId),
      m = one(people, p.personId);
    return (
      back(state.back, state.back === 'works' ? '返回我的作品' : '返回试穿台') +
      `<div class="photo-main"><div class="big">${imageFor(p)}</div>
    <div class="pan"><div class="row"><h1>${esc(p.title)}</h1>
    ${btn('like', icon('heart', 18, p.favorite), 'circle ' + (p.favorite ? 'liked' : ''), p.favorite ? '取消收藏作品' : '收藏作品')}</div>
    ${o ? '<div class="mid"><span class="mini">' + imageFor(o) + '</span>' + esc(o.name) + '</div>' : ''}
    ${m ? '<div class="mid"><span class="smallface">' + avatar(m) + '</span>' + esc(m.name) + '</div>' : ''}
    <p class="explain">${esc(p.mode && p.mode !== 'photo' ? modeNames[p.mode] : p.params?.join(' · ') || p.group)}</p>
    ${p.model ? '<p class="muted">' + esc(p.model) + '</p>' : ''}
    ${p.prompt ? '<details><summary>查看本次提示词</summary><p class="explain prompt">' + esc(p.prompt) + '</p></details>' : ''}
    <div class="controls">${o && m ? go('reuse', '用这套混搭') : ''}
      <a class="act" href="${p.url}" download="${esc(p.title)}.${p.ext}">下载原图</a>
      ${btn('delete-photo', '删除', 'tip')}</div></div></div>`
    );
  }
  function accountPage() {
    const a = account;
    const line = (key, name, desc) =>
      `<div class="row"><span class="line">${icon(key, 19)}${name}</span><small>${esc(desc)}</small></div>`;
    return (
      back() +
      `<div class="covercard"><div class="emblem">${icon('shield', 40)}</div>
    <h1>${a.connected ? 'ChatGPT 已连接' : a.loginPending ? '请在浏览器完成授权' : '连接自己的 ChatGPT 账号'}</h1>
    <p class="explain">登录由 Codex 在官方页面完成，衣见不收集密码或密钥。每次试穿使用当前账号的额度。</p>
    <div class="steps">${line('box', '本地引擎', a.version ? 'Codex ' + a.version : a.installed === false ? '未安装 Codex CLI' : a.loginPending ? '等待授权' : '检查中')}
    ${line('clothes', '本机素材', items.length + ' 套服装 · ' + people.length + ' 位模特')}
    ${line('person', '生成账号', a.connected ? '已登录' : a.loginPending ? '等待浏览器回调' : '未登录')}</div>
    ${a.error ? '<p class="error">' + esc(a.error) + '</p>' : ''}
    ${a.installed === false ? '<p class="explain">请让 Agent 在项目目录执行 <code>python3 start.py --install-codex --check</code>，安装后重新检查。</p>' : ''}
    <div class="controls">${
      a.connected
        ? btn('logout', '退出衣见账号', 'act') + go('desk', '回到试穿台')
        : btn('status', '重新检查', 'act') +
          (a.loginPending || a.installed === false ? '' : go('login', '用 ChatGPT 登录' + icon('arrow')))
    }</div>
    <p class="muted">确认生成后才会发送所选参考图和拍摄要求。账号需要具备图像生成权限。</p></div>`
    );
  }
  function paintHeader() {
    const current =
      state.page === 'photo'
        ? state.back
        : state.page === 'models' || state.page === 'works' || state.page === 'account'
          ? state.page
          : 'desk';
    root.querySelectorAll('nav button').forEach((el) => {
      if (el.dataset.do === current) el.setAttribute('aria-current', 'page');
      else el.removeAttribute('aria-current');
    });
    const n = activeJobs().length;
    $('[data-do="works"]').textContent = '我的作品' + (n ? ' · ' + n : '');
    accountLabel.textContent = account.connected
      ? '已连接'
      : account.loginPending
        ? '授权中'
        : '连接账号';
    $('.acc').classList.toggle('connected', !!account.connected);
  }
  function render() {
    paintHeader();
    stage.innerHTML = {
      desk,
      models: modelList,
      works,
      flat,
      photo,
      edit: editor,
      account: accountPage,
    }[state.page]();
  }
  function show(content) {
    panel.innerHTML = content + '<div id="dialog-error" role="alert"></div>';
    if (!panel.open) panel.showModal();
  }
  function dialogActions(label, action) {
    return `<div class="controls">${btn('close', '取消', 'act')}${go(action, label)}</div>`;
  }
  function editAsset(kind, id = '') {
    const m = kind === 'model',
      o = id ? one(m ? people : items, id) : null;
    const noun = m ? '模特' : '服装';
    if (state.page === 'edit') readEdit();
    show(`<h2>${o ? '编辑' : '导入'}${noun}</h2>
   ${o ? '' : '<label class="field">' + (m ? '人像（不选图片可创建文字模特）' : '平铺图或服装参考图') + '<input id="upload" type="file" accept="image/png,image/jpeg,image/webp"></label>'}
   <label class="field">名称<input id="asset-name" value="${esc(o?.name || '')}" maxlength="120" placeholder="${noun}名称"></label>
   ${m ? '' : select('类别', 'group', family.slice(1, 4), o?.group || '日常')}
   <label class="field">${noun}描述<textarea id="asset-text" rows="4" maxlength="12000" placeholder="有参考图时可留空">${esc(o?.text || '')}</textarea></label>
   <p class="muted">仅保存在这台电脑。支持 8 MB 以内的 PNG、JPEG 和 WebP。</p>
   <div class="row">${o ? btn('remove:' + id, '移出' + noun + '库', 'tip danger') : '<span></span>'}${dialogActions('保存', 'asset:' + kind + ':' + id)}</div>`);
    if (!o)
      $('#upload').onchange = () => {
        const file = $('#upload').files[0];
        if (file && !$('#asset-name').value)
          $('#asset-name').value = file.name.replace(/\.[^.]+$/, '').slice(0, 120);
      };
  }
  function dataURL(file) {
    if (!file) return '';
    if (file.size > 8000000) throw new Error('图片超过 8 MB');
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('图片无法读取'));
      reader.readAsDataURL(file);
    });
  }
  async function saveAsset(kind, id) {
    const name = $('#asset-name').value.trim(),
      text = $('#asset-text').value.trim();
    if (!name) throw new Error('请填写名称');
    const file = $('#upload')?.files[0];
    if (!id && !file && (kind === 'garment' || !text))
      throw new Error(kind === 'garment' ? '请添加一张服装图' : '请添加人像或填写文字模特描述');
    const data = { name, text };
    if (kind === 'garment') data.group = $('[name="group"]').value;
    const result = id
      ? await api('catalog/update', { id, ...data })
      : await api('catalog/upload', { kind, ...data, image: await dataURL(file) });
    panel.close();
    await readCatalog();
    if (kind === 'garment') {
      pick(result.id);
      state.tab = 0;
      state.offset = Math.max(0, Math.floor(items.indexOf(garment()) / 6));
      state.query = '';
    } else selectModel(result.id);
    if (!id) state.page = 'desk';
    toast('已保存到本机');
  }
  async function refreshJobs() {
    clearTimeout(refreshTimer);
    try {
      const prev = tasks;
      tasks = (await api('jobs')).items;
      const finished = tasks.filter(
        (t) => t.status === 'succeeded' && one(prev, t.id)?.status !== 'succeeded',
      );
      if (finished.length) await readPhotos();
      paintHeader();
      if (state.page === 'works') render();
      else if (finished.length && prev.length) {
        if (state.page === 'desk') render();
        toast('试穿完成，已保存到我的作品');
      }
    } catch (e) {
      toast(safeError(e));
    }
    if (activeJobs().length) refreshTimer = setTimeout(refreshJobs, 2600);
  }
  async function readAccount(operation = 'status') {
    clearTimeout(authTimer);
    account = await api('account/' + operation, operation === 'status' ? undefined : {});
    if (account.loginPending)
      authTimer = setTimeout(() => readAccount().catch((e) => toast(safeError(e))), 1800);
    paintHeader();
    if (state.page === 'account') render();
  }
  function openSubmit() {
    if (submitted) return;
    if (!account.connected) {
      state.page = 'account';
      return;
    }
    const ids = state.multi ? state.batch : [state.look];
    if (!ids.length) {
      toast('请先选择 1 至 8 套服装');
      return;
    }
    const duplicate = activeJobs().some((j) => ids.includes(j.garmentId) && j.personId === state.model);
    const label = ids.map((id) => one(items, id).name).join('、');
    show(`<h2>确认试穿</h2><p>${esc(label)} × ${esc(person().name)}</p>
   <p class="muted">${esc(state.mode === 'photo' ? state.params.join(' · ') : modeNames[state.mode])}</p>
   <p class="explain">将向 ChatGPT 发送所选服装、${person().textOnly ? '模特描述' : '人物参考图'}和拍摄要求。共提交 ${ids.length} 个任务，使用你账号的额度。</p>
   ${duplicate ? '<p class="error">相同模特与服装已有任务在处理，确认是否要再次提交。</p>' : ''}
   ${dialogActions('生成 ' + ids.length + ' 张', 'confirm')}`);
  }
  async function submit() {
    if (submitted) return;
    submitted = true;
    const ids = state.multi ? [...state.batch] : [state.look];
    let count = 0,
      warning = '';
    try {
      for (const id of ids) {
        const body = {
          requestId: crypto.randomUUID(),
          garmentId: id,
          personId: state.model,
          mode: state.mode,
          params: state.params,
          extra: state.notes,
        };
        try {
          let job;
          try {
            job = await api('jobs', body);
          } catch (e) {
            if (e.outcome === 'failed' || (e.status && e.status < 500)) throw e;
            // A missing response can mean the server already accepted the job.
            // Look up the original ID exactly once and never resend the POST.
            job = await api('jobs/' + body.requestId).catch(() => null);
            if (job?.id !== body.requestId) throw new Error('unconfirmed');
          }
          tasks.unshift(job);
          count++;
          if (state.multi) state.batch = state.batch.filter((v) => v !== id);
        } catch (e) {
          warning =
            e.outcome === 'failed' || (e.status && e.status < 500)
              ? e.message
              : '未收到任务回执，请先核对我的作品，勿重复提交。';
          if (e.status === 401) account.connected = false;
          break;
        }
      }
      panel.close();
      state.workTab = '任务';
      state.page = 'works';
      if (!state.batch.length) state.multi = false;
      await refreshJobs();
      if (count) await readPhotos();
      if (warning)
        show(
          '<h2>已接收 ' +
            count +
            ' 个任务</h2><p>' +
            esc(warning) +
            '</p>' +
            btn('close', '查看记录', 'act'),
        );
      else toast('已提交 ' + count + ' 个试穿任务');
    } finally {
      submitted = false;
    }
  }
  function usePhoto(p) {
    state.multi = false;
    state.batch = [];
    state.model = p.personId;
    state.pinned = true;
    state.look = p.garmentId;
    state.mode = Object.hasOwn(modeNames, p.mode) ? p.mode : 'photo';
    state.params = p.params || recommended();
    state.notes = p.extra || '';
    state.custom = true;
    state.tab = 0;
    state.query = '';
    state.offset = Math.floor(items.indexOf(garment()) / 6);
    state.page = 'desk';
    storeChoice();
  }
  function confirmAction(message, action, label) {
    show(
      '<h2>' + label + '</h2><p class="explain">' + esc(message) + '</p>' + dialogActions(label, action),
    );
  }
  async function perform(key) {
    const [action, id, other] = key.split(':');
    if (action === 'close') {
      panel.close();
      return;
    }
    if (action === 'confirm') {
      await submit();
      return;
    }
    if (action === 'search' && !state.query) {
      show(
        '<label class="field">搜索名称、颜色或描述<input id="find" maxlength="80" placeholder="例如，蓝色 针织"></label>' +
          dialogActions('搜索', 'filter'),
      );
      return;
    }
    if (action === 'upload') {
      editAsset(id);
      return;
    }
    if (action === 'manage') {
      editAsset(one(items, id) ? 'garment' : 'model', id);
      return;
    }
    if (action === 'asset') {
      await saveAsset(id, other);
      return;
    }
    if (action === 'remove') {
      confirmAction('只移出衣见本地素材库。已生成的作品仍然保留。', 'drop:' + id, '移出素材库');
      return;
    }
    if (action === 'drop') {
      await api('catalog/remove', { id });
      panel.close();
      await readCatalog();
      state.batch = state.batch.filter((k) => k !== id);
      state.page = 'desk';
      if (garment() && person()) pick(state.look);
      return;
    }
    if (action === 'delete-photo') {
      confirmAction(
        '作品和配套说明将一起移走。macOS 可从废纸篓恢复，其他系统可从 data/library-trash 恢复。',
        'trash',
        '删除作品',
      );
      return;
    }
    if (action === 'trash') {
      const result = await api('library/delete', { ids: [state.photo] });
      if (result.failed.length) throw new Error(result.failed[0].error);
      panel.close();
      await readPhotos();
      state.page = state.back;
      return;
    }
    if (action === 'save') {
      applyEdit();
      saveDraft();
      state.page = 'desk';
      return;
    }
    if (action === 'load') {
      const d = drafts()[Number(id)];
      if (d) usePhoto(d);
      return;
    }
    if (action === 'unsave') {
      const list = drafts();
      list.splice(Number(id), 1);
      localStorage.setItem(draftKey, JSON.stringify(list));
      return;
    }
    if (action === 'worktab') {
      state.workTab = id;
      state.workOffset = 0;
      return;
    }
    if (action === 'workpage') {
      state.workOffset = Number(id);
      return;
    }
    if (action === 'works') {
      state.page = 'works';
      await readPhotos();
      await refreshJobs();
      return;
    }
    if (action === 'account' || action === 'status') {
      state.page = 'account';
      render();
      await readAccount();
      return;
    }
    if (action === 'logout') {
      confirmAction('只退出衣见的独立账号，不会删除本地素材或作品。', 'signout', '退出账号');
      return;
    }
    if (action === 'signout' || action === 'login') {
      panel.close();
      await readAccount(action === 'signout' ? 'logout' : 'login');
      return;
    }
    if (action === 'cancel') {
      await api('jobs/cancel', { id });
      await refreshJobs();
      return;
    }
    if (action === 'desk' || action === 'models' || action === 'flat') {
      state.page = action;
      return;
    }
    if (action === 'cat') {
      state.tab = Number(id);
      state.offset = 0;
    }
    if (action === 'page') state.offset = Number(id);
    if (action === 'multi') {
      state.multi = !state.multi;
      state.batch = [];
    }
    if (action === 'all' || action === 'search' || action === 'filter') {
      state.query = action === 'filter' ? $('#find').value.trim() : '';
      panel.close();
      state.offset = 0;
      if (action === 'all') state.tab = 0;
    }
    if (action === 'wear') {
      if (state.multi) {
        if (state.batch.includes(id)) {
          state.batch = state.batch.filter((k) => k !== id);
          if (id === state.look && state.batch.length) pick(state.batch.at(-1));
          return;
        }
        if (state.batch.length >= 8) {
          toast('一次最多选择 8 套');
          return;
        }
        state.batch.push(id);
        state.pinned = true;
      }
      pick(id);
    }
    if (action === 'face' || action === 'choose') {
      selectModel(id);
      state.page = 'desk';
    }
    if (action === 'pin') {
      state.pinned = !state.pinned;
      pick(state.look);
    }
    if (action === 'heart') {
      const o = garment(),
        result = await api('catalog/update', { id: o.id, favorite: !o.favorite });
      Object.assign(o, result);
    }
    if (action === 'like') {
      const p = one(photos, state.photo);
      Object.assign(p, await api('library/favorite', { id: p.id, favorite: !p.favorite }));
    }
    if (action === 'photo') {
      state.photo = id;
      state.back = state.page;
      state.page = 'photo';
    }
    if (action === 'reuse') {
      usePhoto(one(photos, state.photo));
    }
    if (action === 'edit') {
      editing = { mode: state.mode, params: state.params.slice(), notes: state.notes };
      state.page = 'edit';
    }
    if (action === 'reset') editing = { mode: 'photo', params: recommended(), notes: '' };
    if (action === 'mode') {
      readEdit();
      editing.mode = id;
    }
    if (action === 'random') {
      readEdit();
      const alternatives = [
        ['慢步向前', '城市街头', '街头随拍', '全身'],
        ['正面站立', '暖色影棚', '时尚杂志', '全身'],
        ['侧身回眸', '庭院回廊', '柔光写真', '大半身'],
        ['回头看镜头', '夜色街头', '直闪摄影', '大半身'],
        ['低头侧身', '绿荫树下', '自然随拍', '大半身'],
        ['自然站立', '旧城书店', '复古胶片', '全身'],
        ['倚窗站立', '落地窗边', '自然手机感', '半身'],
      ].filter((p) => p[1] !== editing.params[1]);
      editing.params = alternatives[Math.floor(Math.random() * alternatives.length)];
    }
    if (action === 'apply' || action === 'start') {
      applyEdit();
      state.page = 'desk';
    }
    if (action === 'try' || action === 'start') openSubmit();
  }
  let busy = false;
  root.addEventListener('click', async (e) => {
    const el = e.target.closest('[data-do]');
    if (!el || el.disabled || busy) return;
    const key = el.dataset.do,
      was = state.page;
    busy = true;
    el.disabled = true;
    try {
      await perform(key);
      if (!panel.open) {
        render();
        if (was !== state.page || key.startsWith('wear:')) window.scrollTo(0, 0);
      }
    } catch (e) {
      const text = e instanceof TypeError ? safeError(e) : e.message;
      if (panel.open) $('#dialog-error').textContent = text;
      else toast(text);
    } finally {
      el.disabled = false;
      busy = false;
    }
  });
  panel.addEventListener('cancel', (e) => {
    if (busy) e.preventDefault();
  });
  panel.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.id === 'find') panel.querySelector('[data-do=filter]').click();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !panel.open && !busy) {
      state.page = 'desk';
      render();
    }
  });
  async function boot() {
    stage.innerHTML = '<div class="empty">正在打开衣橱…</div>';
    try {
      await readCatalog();
      await readPhotos();
      let prefs = {};
      try {
        prefs = JSON.parse(localStorage.getItem(storageKey)) || {};
      } catch {}
      const hash = location.hash.slice(1);
      const linked = new URLSearchParams(
        hash.startsWith('wardrobe?') ? hash.slice('wardrobe?'.length) : '',
      );
      if (hash === 'library' || hash === 'works') state.page = 'works';
      if (hash === 'models') state.page = 'models';
      if (one(people, prefs.model)) {
        state.model = prefs.model;
        state.pinned = !!prefs.pinned;
      }
      if (garment() && person()) {
        pick(one(items, linked.get('garment'))?.id || one(items, prefs.look)?.id || state.look);
        state.offset = Math.floor(items.indexOf(garment()) / 6);
      }
      render();
      refreshJobs();
      if (new URLSearchParams(location.search).get('create') === '1') {
        editAsset('garment');
        $('#asset-text').value = (new URLSearchParams(hash).get('prompt') || '').slice(0, 12000);
      }
      readAccount().catch((e) => toast(safeError(e)));
    } catch (e) {
      stage.innerHTML = '<div class="empty">衣橱读取失败，请检查数据目录后刷新。</div>';
    }
  }
  boot();
})();
