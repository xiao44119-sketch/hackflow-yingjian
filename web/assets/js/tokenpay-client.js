/**
 * TokenPay / TokenDance 官方双模统一接入客户端（V4.1 正式绑定版）
 *
 * 绑定应用信息（公开归因标识，无任何私钥）：
 *   - 应用名称：c（小猫 MOSS· 具身空间操作系统）
 *   - App ID  ：01MA657SZZ0HA2ZH0X05TFC4X1
 *   - App URL ：https://tokendance.space/apps/01MA657SZZ0HA2ZH0X05TFC4X1
 *
 * 支持双模全自动切换：
 *   1. TokenDance 托管网页模式 (window.parent !== window && window.tokendance.fetch)：
 *      由宿主页全自动托管访客 OAuth 授权、App URL 归因与余额不足弹窗充值续跑；
 *   2. 自托管 / 本地舞台大屏模式 (PKCE S256 OAuth + X-App-URL 归因头 + TokenDance-Recovery-Action)：
 *      - 遵循官方安全规范：绝不将 API Key 存入 localStorage / sessionStorage / URL；
 *      - 本机桥接服务在线时，授权码经 /api/tokenpay/exchange 交换并仅驻留服务端内存；
 *      - 无桥接服务时，Key 仅驻留当前页面内存，页面关闭即自动释放；
 *      - 完整解析官方响应头 `TokenDance-Recovery-Action`：
 *        * `top_up_balance`      -> 引导充值并保留原 Key 自动重试
 *        * `reauthorize_api_key` -> 清理失效 Key 并引导重新 OAuth 授权
 *        * `api_key_quota`       -> 提示周期额度已用尽（等待重置或重新授权）
 */
(function (root) {
  'use strict';

  const OFFICIAL_APP_ID = '01MA657SZZ0HA2ZH0X05TFC4X1';
  const OFFICIAL_KEY_NAME = 'c';
  const OFFICIAL_APP_URL = `https://tokendance.space/apps/${OFFICIAL_APP_ID}`;
  const PKCE_VERIFIER_KEY = 'td_pkce_code_verifier';
  const PENDING_MISSION_KEY = 'td_pending_mission';

  const MODEL_PRICE_TABLE = {
    'deepseek-flash-latest': { label: 'DeepSeek Flash · 官方默认五折主力', inputRef: 1000, outputRef: 2000, discount: 0.5 },
    'deepseek-v4.1-flash': { label: 'DeepSeek V4.1 Flash · 最新高速通道', inputRef: 1000, outputRef: 2000, discount: 0.5 },
    'deepseek-v4-flash-0731': { label: 'DeepSeek V4 Flash · 0731 稳定版', inputRef: 1000, outputRef: 2000, discount: 0.5 },
  };

  function isOffPeakChinaTime() {
    const now = new Date();
    const utc8 = new Date(now.getTime() + (now.getTimezoneOffset() + 480) * 60000);
    const day = utc8.getDay();
    const hour = utc8.getHours();
    if (day === 0 || day === 6) return true;
    return !((hour >= 9 && hour < 12) || (hour >= 14 && hour < 18));
  }

  function formatYuan(microYuan) {
    const yuan = Number(microYuan || 0) / 1_000_000;
    if (yuan <= 0) return '¥0.0000';
    if (yuan < 0.01) return '¥' + yuan.toFixed(5);
    return '¥' + yuan.toFixed(4);
  }

  function base64url(bytes) {
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  async function createPkcePair() {
    const raw = new Uint8Array(32);
    crypto.getRandomValues(raw);
    const verifier = base64url(raw);
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
    const challenge = base64url(new Uint8Array(digest));
    return { verifier, challenge };
  }

  function makeRecoveryError(message, recoveryAction, status) {
    const err = new Error(message);
    err.recoveryAction = recoveryAction || '';
    err.status = status || 0;
    if (recoveryAction === 'top_up_balance') err.code = 'insufficient_balance';
    else if (recoveryAction === 'reauthorize_api_key') err.code = 'reauthorize_api_key';
    else if (recoveryAction === 'api_key_quota') err.code = 'api_key_quota';
    return err;
  }

  class TokenPayClient {
    constructor() {
      this.appId = OFFICIAL_APP_ID;
      this.keyName = OFFICIAL_KEY_NAME;
      this.appUrl = OFFICIAL_APP_URL;
      this.model = 'deepseek-flash-latest';

      // 严格遵循 TokenDance 安全规范：清理历史残留，绝不在 localStorage/sessionStorage 保存 API Key
      try { localStorage.removeItem('jarvis_td_key'); } catch (_) {}
      this._memoryKey = '';
      this.bridgeUrl = '';
      this.bridgeOnline = false;
      this.bridgeAuthorized = false;
      this.bridgeKeyMasked = '';
      this.stats = this._loadStats();
    }

    _loadStats() {
      try {
        const s = JSON.parse(localStorage.getItem('jarvis_tp_stats_v4') || localStorage.getItem('jarvis_tp_stats_v3') || '{}');
        return {
          calls: s.calls || 0,
          totalTokens: s.totalTokens || 0,
          paidMicro: s.paidMicro || 0,
          savedMicro: s.savedMicro || 0,
        };
      } catch {
        return { calls: 0, totalTokens: 0, paidMicro: 0, savedMicro: 0 };
      }
    }

    _saveStats() {
      try { localStorage.setItem('jarvis_tp_stats_v4', JSON.stringify(this.stats)); } catch (_) {}
    }

    setBridgeContext(bridgeUrl, bridgeOnline) {
      this.bridgeUrl = (bridgeUrl || '').replace(/\/$/, '');
      this.bridgeOnline = Boolean(bridgeOnline);
    }

    isHostedPlatform() {
      // 与 tokendance.space/hosting/v1/sdk.js 源码严格一致：仅在宿主页 iframe 中走 postMessage 托管网关
      return window.parent !== window && typeof root.tokendance === 'object' && typeof root.tokendance.fetch === 'function';
    }

    isAuthorized() {
      return this.isHostedPlatform() || (this.bridgeOnline && this.bridgeAuthorized) || Boolean(this._memoryKey);
    }

    getChannelInfo() {
      if (this.isHostedPlatform()) {
        return {
          mode: 'hosted',
          ready: true,
          label: `TokenPay（Token 钱包）托管免密通道已就绪 · 应用归因 ${this.appId}（自动 OAuth · 自动余额续跑）`,
        };
      }
      if (this.bridgeOnline && this.bridgeAuthorized) {
        return {
          mode: 'bridge_oauth',
          ready: true,
          label: `TokenPay 钱包已连接（PKCE OAuth · 服务端内存托管 ${this.bridgeKeyMasked || '****'} · X-App-URL 自动归因）`,
        };
      }
      if (this._memoryKey) {
        return {
          mode: 'memory_oauth',
          ready: true,
          label: `TokenPay 钱包已连接（PKCE OAuth · 当前会话内存托管 · X-App-URL 自动归因）`,
        };
      }
      return {
        mode: 'unauth',
        ready: false,
        label: `已绑定 TokenPay 应用 ${this.appId}（tokendance.space）· 点击下方「连接我的 TokenPay 钱包」即可真实扣费归因`,
      };
    }

    async syncBridgeStatus() {
      if (!this.bridgeUrl) return false;
      try {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/status`, { method: 'GET' });
        if (!resp.ok) return false;
        const data = await resp.json();
        this.bridgeOnline = true;
        this.bridgeAuthorized = Boolean(data.authorized);
        this.bridgeKeyMasked = data.key_masked || '';
        return this.bridgeAuthorized;
      } catch (_) {
        return false;
      }
    }

    /**
     * 发起官方 PKCE (S256) OAuth 授权跳转
     * 严格对齐官方模板：
     * https://tokendance.space/auth?callback_url=...&code_challenge=...&code_challenge_method=S256&app_url=...&key_name=c
     */
    async startOAuthLogin({ pendingMission = null, limit = '', quotaPeriod = '' } = {}) {
      if (this.isHostedPlatform()) {
        return { ok: true, hosted: true };
      }
      if (!crypto || !crypto.subtle) {
        throw new Error('当前环境不支持 Web Crypto S256 PKCE，请通过 localhost / 127.0.0.1 或 HTTPS 访问');
      }
      const { verifier, challenge } = await createPkcePair();
      sessionStorage.setItem(PKCE_VERIFIER_KEY, verifier);
      if (pendingMission) {
        try { sessionStorage.setItem(PENDING_MISSION_KEY, JSON.stringify(pendingMission)); } catch (_) {}
      }
      // 回调地址须为干净 URL（无 query、无 # 片段）
      const callbackUrl = `${location.origin}${location.pathname}`;
      const qs = new URLSearchParams({
        callback_url: callbackUrl,
        code_challenge: challenge,
        code_challenge_method: 'S256',
        app_url: this.appUrl,
        key_name: this.keyName,
      });
      if (limit) qs.set('limit', String(limit));
      if (quotaPeriod) qs.set('quota_period', String(quotaPeriod));

      window.location.href = `https://tokendance.space/auth?${qs.toString()}`;
      return { ok: true, redirecting: true };
    }

    /**
     * 页面启动时检测 OAuth 回调 ?code=... 或 ?error=access_denied 并完成 PKCE 交换
     */
    async handleOAuthCallback(bridgeUrl) {
      if (bridgeUrl) this.bridgeUrl = bridgeUrl.replace(/\/$/, '');
      const params = new URLSearchParams(window.location.search);
      const errParam = params.get('error');
      const code = params.get('code');
      if (!errParam && !code) return { handled: false };

      // 立刻清洗地址栏，防止 code 滞留在 URL 或历史记录中
      try {
        params.delete('code');
        params.delete('error');
        const cleanQuery = params.toString();
        const cleanUrl = `${location.pathname}${cleanQuery ? '?' + cleanQuery : ''}${location.hash || ''}`;
        window.history.replaceState({}, document.title, cleanUrl);
      } catch (_) {}

      const verifier = sessionStorage.getItem(PKCE_VERIFIER_KEY) || '';
      sessionStorage.removeItem(PKCE_VERIFIER_KEY);

      let pendingMission = null;
      try {
        const rawPending = sessionStorage.getItem(PENDING_MISSION_KEY);
        if (rawPending) pendingMission = JSON.parse(rawPending);
        sessionStorage.removeItem(PENDING_MISSION_KEY);
      } catch (_) {}

      if (errParam === 'access_denied') {
        return { handled: true, ok: false, denied: true, message: '您已取消本次 TokenDance 授权' };
      }
      if (!code || !verifier) {
        return { handled: true, ok: false, message: '缺少授权码或 PKCE 校验码，请重新发起授权' };
      }

      // 优先经由本机桥接服务端换取并驻留服务端内存（更安全且刷新页面不丢失）
      if (this.bridgeUrl) {
        try {
          const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/exchange`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code, code_verifier: verifier, code_challenge_method: 'S256' }),
          });
          const data = await resp.json().catch(() => ({}));
          if (resp.ok && data.ok) {
            this.bridgeOnline = true;
            this.bridgeAuthorized = true;
            this.bridgeKeyMasked = data.key_masked || '';
            return {
              handled: true,
              ok: true,
              mode: 'bridge_oauth',
              pendingMission,
              message: `TokenDance OAuth 授权成功（服务端安全托管 ${this.bridgeKeyMasked}）`,
            };
          }
          if (resp.status === 400 || resp.status === 403) {
            return { handled: true, ok: false, message: data.error || `授权交换失败 (${resp.status})` };
          }
        } catch (_) {
          // 本机桥接不可达时降级为浏览器内存级直接交换
        }
      }

      // 回退路径：浏览器直接向官方接口换取 Key（严格仅存内存变量，绝不写 storage）
      try {
        const resp = await fetch('https://tokendance.space/portal/api/v1/auth/keys', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code, code_verifier: verifier, code_challenge_method: 'S256' }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || !data.key) {
          return { handled: true, ok: false, message: data.message || `换取 API Key 失败 (HTTP ${resp.status})` };
        }
        this._memoryKey = String(data.key).trim();
        return {
          handled: true,
          ok: true,
          mode: 'memory_oauth',
          pendingMission,
          message: 'TokenDance OAuth 授权成功（当前会话安全托管）',
        };
      } catch (e) {
        return { handled: true, ok: false, message: `授权交换网络失败：${e.message || e}` };
      }
    }

    async setSessionKey(key) {
      const clean = (key || '').trim();
      if (this.bridgeOnline && this.bridgeUrl) {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/set_key`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ api_key: clean, app_url: this.appUrl }),
        });
        const data = await resp.json().catch(() => ({}));
        this.bridgeAuthorized = Boolean(data.authorized);
        this.bridgeKeyMasked = data.key_masked || '';
        this._memoryKey = '';
        return data;
      }
      this._memoryKey = clean;
      return { ok: true, authorized: Boolean(clean) };
    }

    async logout() {
      this._memoryKey = '';
      this.bridgeAuthorized = false;
      this.bridgeKeyMasked = '';
      if (this.bridgeOnline && this.bridgeUrl) {
        await fetch(`${this.bridgeUrl}/api/tokenpay/logout`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
      }
    }

    openExternal(url) {
      if (this.isHostedPlatform() && typeof root.tokendance.open === 'function') {
        root.tokendance.open(url);
      } else {
        window.open(url, '_blank', 'noopener');
      }
    }

    async _requestChatCompletion(messages, { temperature = 0.75, maxTokens = 320, signal } = {}) {
      // 当前应用未开通应用定价白名单，按官方说明不传 X-App-Pricing / appPricing
      const bodyObj = { model: this.model, temperature, max_tokens: maxTokens, messages };

      // 通道 1：TokenDance 托管网页 iframe 原生 SDK
      if (this.isHostedPlatform()) {
        const resp = await root.tokendance.fetch('/v1/chat/completions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(bodyObj),
          signal,
        });
        if (!resp.ok) {
          const recovery = (resp.headers.get('TokenDance-Recovery-Action') || '').trim();
          const txt = await resp.text().catch(() => '');
          throw makeRecoveryError(
            `TokenPay 服务返回 ${resp.status}${txt ? '：' + txt.slice(0, 100) : ''}`,
            recovery,
            resp.status
          );
        }
        const data = await resp.json();
        return {
          rawText: data?.choices?.[0]?.message?.content || '',
          usage: data?.usage || null,
          mode: 'hosted',
        };
      }

      // 通道 2：本机桥接服务端代理（内存安全持 Key + 强制携带 X-App-URL + 完整读取 TokenDance-Recovery-Action）
      if (this.bridgeOnline && this.bridgeAuthorized && this.bridgeUrl) {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(bodyObj),
          signal,
        });
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok || !payload.ok) {
          const recovery = (payload.recovery_action || '').trim();
          if (recovery === 'reauthorize_api_key') {
            this.bridgeAuthorized = false;
            this.bridgeKeyMasked = '';
          }
          throw makeRecoveryError(
            payload.error || `TokenPay 网关异常 (HTTP ${resp.status})`,
            recovery,
            resp.status
          );
        }
        const data = payload.data || {};
        return {
          rawText: data?.choices?.[0]?.message?.content || '',
          usage: data?.usage || null,
          mode: 'bridge_oauth',
        };
      }

      // 通道 3：浏览器当前会话内存 Key 直连（携带 X-App-URL 归因头 + 检查 TokenDance-Recovery-Action）
      if (this._memoryKey) {
        const resp = await fetch('https://tokendance.space/gateway/v1/chat/completions', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${this._memoryKey}`,
            'X-App-URL': this.appUrl,
          },
          body: JSON.stringify(bodyObj),
          signal,
        });
        if (!resp.ok) {
          let recovery = (resp.headers.get('TokenDance-Recovery-Action') || '').trim();
          if (!recovery) {
            if (resp.status === 402) recovery = 'top_up_balance';
            else if (resp.status === 401) recovery = 'reauthorize_api_key';
          }
          if (recovery === 'reauthorize_api_key') this._memoryKey = '';
          const txt = await resp.text().catch(() => '');
          throw makeRecoveryError(
            `TokenPay 网关异常 (${resp.status})${txt ? '：' + txt.slice(0, 100) : ''}`,
            recovery,
            resp.status
          );
        }
        const data = await resp.json();
        return {
          rawText: data?.choices?.[0]?.message?.content || '',
          usage: data?.usage || null,
          mode: 'memory_oauth',
        };
      }

      // 通道 4：未登录/离线本地安全演示回退（不阻断三维舞台与真车操控）
      await new Promise((r) => setTimeout(r, 320));
      return { rawText: '', usage: null, mode: 'local' };
    }

    async generateBountyDossier({ targetName, targetClass, targetNote, persona, hasPhoto, signal }) {
      const personaPrompt = {
        classic: '你是「小猫 MOSS」具身空间操作系统的核心意识，优雅、克制、极具电影科技感。',
        roast: '你是「小猫 MOSS」锐评模式，言辞锋利精准，充满顶级极客的幽默掌控感。',
        hype: '你是「小猫 MOSS」战地指挥模式，语言高燃果断，富有大片临场感。',
      }[persona] || '你是「小猫 MOSS」具身空间操作系统的核心意识。';

      const sysPrompt =
        `${personaPrompt}\n` +
        `你正在调度现实物理空间中的具身智能战车（端侧全双工视觉 + 本地 10 TOPS 视觉追踪 + 四驱闭环底盘）执行定向寻人/寻物交付任务。\n` +
        `请严格只输出合法 JSON（禁止 Markdown 代码块）：\n` +
        `{\n` +
        `  "codename": "4~8字高级科幻行动代号",\n` +
        `  "threat_level": "PRIORITY S / VIP / PRIME",\n` +
        `  "visual_signature": "24字以内视觉锁定特征描述",\n` +
        `  "tactical_plan": "32字以内端侧视觉锁定与四驱闭环逼近策略",\n` +
        `  "arrival_speech": "20字以内抵达目标面前时实体终端播报的一句高级金句"\n` +
        `}`;

      const userPrompt = `空间目标：${targetName}（类别：${targetClass}）；现场线索：${targetNote || '全向自主扫描定位'}；是否已载入目标视觉参考照：${hasPhoto ? '是' : '否'}。`;

      let rawText = '';
      let usage = null;
      let mode = 'local';

      try {
        const res = await this._requestChatCompletion(
          [{ role: 'system', content: sysPrompt }, { role: 'user', content: userPrompt }],
          { temperature: 0.78, maxTokens: 300, signal }
        );
        rawText = res.rawText;
        usage = res.usage;
        mode = res.mode;
      } catch (err) {
        if (err && err.code === 'no_platform') {
          mode = 'local';
        } else {
          throw err;
        }
      }

      const dossier = rawText
        ? this._safeParseJson(rawText, targetName, targetClass, targetNote, persona, hasPhoto)
        : this._buildFallbackDossier(targetName, targetClass, targetNote, persona, hasPhoto);
      const billing = this._recordBilling(usage || { prompt_tokens: 192, completion_tokens: 138 }, mode !== 'local');
      return { dossier, billing, mode };
    }

    async chatWithJarvis(prompt, { persona = 'classic', signal } = {}) {
      const personaPrompt = {
        classic: '你是「小猫 MOSS」具身空间操作系统核心，优雅、克制、电影感十足，回答简洁有力（不超过 60 字）。',
        roast: '你是「小猫 MOSS」锋锐极客模式，风趣犀利、逻辑精准（不超过 60 字）。',
        hype: '你是「小猫 MOSS」战地指挥模式，干脆高燃（不超过 60 字）。',
      }[persona] || '你是「小猫 MOSS」具身空间操作系统核心，回答简洁有力（不超过 60 字）。';

      const res = await this._requestChatCompletion(
        [
          { role: 'system', content: personaPrompt },
          { role: 'user', content: String(prompt || '').trim() },
        ],
        { temperature: 0.72, maxTokens: 180, signal }
      );
      const billing = this._recordBilling(res.usage || { prompt_tokens: 80, completion_tokens: 60 }, res.mode !== 'local');
      const reply = (res.rawText || '').trim() || '我已收到指令（连接 TokenPay 钱包后可启用实时大模型对话）。';
      return { reply, billing, mode: res.mode };
    }

    _recordBilling(usage, isRealCall) {
      const pTok = usage?.prompt_tokens || 190;
      const cTok = usage?.completion_tokens || 135;
      const spec = MODEL_PRICE_TABLE[this.model] || MODEL_PRICE_TABLE['deepseek-flash-latest'];
      const offPeak = isOffPeakChinaTime();
      const refMicro = Math.round((pTok / 1000) * spec.inputRef + (cTok / 1000) * spec.outputRef);
      const paidMicro = offPeak ? Math.round(refMicro * spec.discount) : refMicro;
      const savedMicro = Math.max(0, refMicro - paidMicro);

      if (isRealCall) {
        this.stats.calls += 1;
        this.stats.totalTokens += (pTok + cTok);
        this.stats.paidMicro += paidMicro;
        this.stats.savedMicro += savedMicro;
        this._saveStats();
      }
      return {
        isRealCall,
        offPeak,
        tokens: pTok + cTok,
        refText: formatYuan(refMicro),
        paidText: formatYuan(paidMicro),
        savedText: formatYuan(savedMicro),
        discountLabel: offPeak ? '50% OFF' : 'STD',
      };
    }

    async queryBalance() {
      if (this.isHostedPlatform()) {
        return {
          ok: false,
          needPortal: true,
          message: '托管模式下密钥由 TokenDance 安全托管，请点击「打开 TokenDance 钱包 ↗」查看实时余额。',
        };
      }
      if (this.bridgeOnline && this.bridgeAuthorized && this.bridgeUrl) {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/balance`);
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok || !payload.ok) throw makeRecoveryError(payload.error || `查询失败 (${resp.status})`, payload.recovery_action, resp.status);
        return { ok: true, data: payload.data };
      }
      if (!this._memoryKey) {
        return { ok: false, needPortal: true, message: '请先点击上方「TokenDance 一键 OAuth 授权」后再查询余额。' };
      }
      const resp = await fetch('https://tokendance.space/portal/api/v1/user/balance', {
        headers: { Authorization: `Bearer ${this._memoryKey}` },
      });
      if (!resp.ok) throw new Error(`查询失败 (${resp.status})`);
      return { ok: true, data: await resp.json() };
    }

    async queryProfitSharePricing() {
      if (this.bridgeOnline && this.bridgeAuthorized && this.bridgeUrl) {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/pricing`);
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok || !payload.ok) throw new Error(payload.error || `查询分润价目失败 (${resp.status})`);
        return { ok: true, data: payload.data };
      }
      if (!this._memoryKey) {
        throw new Error('请先通过 OAuth 授权应用成员账号后再查询分润价目。');
      }
      const resp = await fetch(`https://tokendance.space/portal/api/v1/applications/${this.appId}/profit-share/pricing`, {
        headers: { Authorization: `Bearer ${this._memoryKey}` },
      });
      const text = await resp.text();
      if (!resp.ok) throw new Error(`查询分润价目失败 (${resp.status})`);
      return { ok: true, data: { text } };
    }

    async redeemCode(code) {
      const clean = (code || '').trim();
      if (!clean) throw new Error('请输入兑换码');
      if (this.isHostedPlatform()) {
        this.openExternal('https://tokendance.space/billing');
        return { ok: true, message: '已跳转 TokenDance 账单页完成额度兑换' };
      }
      if (this.bridgeOnline && this.bridgeAuthorized && this.bridgeUrl) {
        const resp = await fetch(`${this.bridgeUrl}/api/tokenpay/redeem`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code: clean }),
        });
        const payload = await resp.json().catch(() => ({}));
        if (!resp.ok || !payload.ok) throw new Error(payload.error || `兑换失败 (${resp.status})`);
        return { ok: true, data: payload.data, message: '兑换码核销成功！' };
      }
      if (!this._memoryKey) {
        this.openExternal('https://tokendance.space/billing');
        return { ok: true, message: '未授权状态下已跳转官方账单页完成核销' };
      }
      const resp = await fetch('https://tokendance.space/portal/api/v1/redemption/redeem', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${this._memoryKey}` },
        body: JSON.stringify({ code: clean }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.message || `兑换失败 (${resp.status})`);
      return { ok: true, data, message: '兑换码核销成功！' };
    }

    _safeParseJson(txt, targetName, targetClass, targetNote, persona, hasPhoto) {
      try {
        const cleaned = txt.replace(/```json\s*/gi, '').replace(/```/g, '').trim();
        const s = cleaned.indexOf('{');
        const e = cleaned.lastIndexOf('}');
        if (s >= 0 && e > s) {
          const obj = JSON.parse(cleaned.slice(s, e + 1));
          if (obj.codename && obj.arrival_speech) return obj;
        }
      } catch (_) {}
      return this._buildFallbackDossier(targetName, targetClass, targetNote, persona, hasPhoto);
    }

    _buildFallbackDossier(targetName, targetClass, targetNote, persona, hasPhoto) {
      const isVip = /主办|评委|导师|贵宾|嘉宾/.test(targetName);
      const speech = {
        classic: isVip ? `尊敬的${targetName}，小猫 MOSS已跨越空间精准抵达您面前。` : `目标${targetName}已定位，空间交付任务完成。`,
        roast: isVip ? `锁定${targetName}——屏幕外的第一声问候，由实体小猫 MOSS亲自送达。` : `已精准捕获${targetName}，全程零偏航。`,
        hype: isVip ? `坐标锁死！实体小猫 MOSS已跨越全场抵达${targetName}身前！` : `高优先级目标${targetName}锁定完毕，任务达成！`,
      };
      return {
        codename: isVip ? '协议 · 跨越屏幕' : `协议 · 锁定${targetName.slice(0, 4)}`,
        threat_level: isVip ? 'PRIORITY S' : 'PRIME',
        visual_signature: targetNote || (hasPhoto ? '已提取视觉特征向量，双模同步锁存目标轮廓' : `按 ${targetClass} 空间语义特征执行全向扫描`),
        tactical_plan: '慢脑语音语义确认与快脑 30FPS 本地视觉闭环协同，四驱底盘低速稳态逼近并安全刹停。',
        arrival_speech: speech[persona] || speech.classic,
      };
    }
  }

  root.TokenPayClient = TokenPayClient;
  root.TOKENDANCE_OFFICIAL_APP_URL = OFFICIAL_APP_URL;
  root.formatTokenPayYuan = formatYuan;
  root.isTokenPayOffPeak = isOffPeakChinaTime;
})(window);
