// Grants belong to the confirmed batch, never to a browser or an account.
globalThis.AlchemyAssetConsent = (() => {
  function scopes(roles) {
    return {
      portrait_identity_allowed: roles.includes("portrait_identity"),
      logo_or_trademark_allowed: roles.includes("logo_overlay") || roles.includes("logo_reference"),
    };
  }

  function confirmUse(count, roles, uploaded = false) {
    const requested = scopes(roles);
    const english = document.documentElement.lang.startsWith("en");
    const lines = [english
      ? `I have permission to ${uploaded ? "use" : "upload and use"} ${count} reference image${count === 1 ? "" : "s"} for AI image generation.`
      : `我确认有权${uploaded ? "使用" : "上传并使用"}这 ${count} 张参考图进行 AI 生图。`];
    if (requested.portrait_identity_allowed) {
      lines.push(english ? "I have permission to use the depicted people’s likenesses as identity references." : "我已取得将图中人物肖像用于身份参考的授权。");
    }
    if (requested.logo_or_trademark_allowed) {
      lines.push(english ? "I have permission to use the logos or trademarks in these images." : "我已取得使用图中 Logo 或商标的授权。");
    }
    lines.push(english ? "Select OK to confirm these permissions." : "点击确定，确认以上授权。");
    if (window.confirm(lines.join("\n")) !== true) return null;
    return Object.freeze({ user_confirmed_rights: true, ...requested });
  }

  function forAssets(assets, ids, roles) {
    const selected = ids.map(id => assets.find(asset => asset.asset_id === id));
    if (selected.some(asset => !asset)) throw new Error("请重新选择需要授权的素材。");
    const required = scopes(roles);
    const missing = selected.filter(({ confirmedUse }) => !confirmedUse?.user_confirmed_rights ||
      Object.keys(required).some(key => required[key] && !confirmedUse[key]));
    if (missing.length) {
      const grant = confirmUse(missing.length, roles, true);
      if (!grant) throw new Error("未确认素材授权，已保留当前素材。");
      for (const asset of missing) asset.confirmedUse = grant;
    }
    return selected.flatMap(asset => roles.map(role => {
      const scope = scopes([role]);
      const grant = asset.confirmedUse;
      return { assetId: asset.asset_id, role, consent: {
        user_confirmed_rights: grant.user_confirmed_rights,
        portrait_identity_allowed: scope.portrait_identity_allowed && grant.portrait_identity_allowed,
        logo_or_trademark_allowed: scope.logo_or_trademark_allowed && grant.logo_or_trademark_allowed,
      } };
    }));
  }

  return Object.freeze({ confirmUse, forAssets });
})();
