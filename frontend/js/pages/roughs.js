/* 宝石切磨鉴证台 · roughs */
(function () {
  GF.bindPage({
    active: 'roughs',
    apiBase: '/api/roughs',
    preferredKeys: ['id', 'rough_no', 'stone_no', 'plan_no', 'grit', 'status', 'note'],
    formMap: {
      grit: (v) => Number(v),
    },
  });

  // gf f03：腰棱角工艺灯 + 变更单轨
  function lampHtml(lamp) {
    const color = lamp.color === 'green' ? 'lamp-green' : 'lamp-red';
    const text = lamp.color === 'green' ? '可改腰棱（绿）' : '禁改腰棱（红）';
    return `<span class="lamp ${color}"><span class="dot"></span>${GF.esc(text)} · 态：${GF.esc(lamp.status || '未知')}</span>`;
  }

  async function loadGirdle() {
    const roughNo = document.getElementById('girdle-rough')?.value?.trim();
    if (!roughNo) { GF.flash('请填写粗磨号', true); return; }
    const lampBox = document.getElementById('girdle-lamp');
    const rejectBox = document.getElementById('girdle-reject');
    try {
      const view = await GF.api('GET', `/api/girdle/${encodeURIComponent(roughNo)}/view`);
      lampBox.innerHTML = lampHtml(view.lamp);
      rejectBox.innerHTML = (view.reject_reasons || [])
        .map((r) => `<li>${GF.esc(r)}</li>`).join('');
      document.getElementById('girdle-pending').textContent =
        JSON.stringify(view.in_progress || [], null, 2);
      document.getElementById('girdle-official').textContent =
        JSON.stringify(view.official || [], null, 2);
    } catch (ex) {
      lampBox.textContent = String(ex.message || ex);
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btn-girdle-lamp')?.addEventListener('click', loadGirdle);
    document.getElementById('girdle-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const roughNo = document.getElementById('girdle-rough')?.value?.trim();
      if (!roughNo) { GF.flash('请先填写并对灯粗磨号', true); return; }
      const fd = new FormData(e.target);
      const body = {
        change_no: fd.get('change_no'),
        target_angle: Number(fd.get('target_angle')),
      };
      try {
        await GF.api('POST', `/api/girdle/${encodeURIComponent(roughNo)}/change`, body);
        GF.flash('腰棱定档成功（工艺正式档落一行）', false);
        e.target.reset();
        await loadGirdle();
      } catch (ex) {
        // 拒因贴在粗磨条（红条），不写工艺档
        GF.flash(`改腰棱被拒：${ex.message || ex}`, true);
        await loadGirdle();
      }
    });
  });
})();
