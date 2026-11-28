(() => {
  if (window.__pcrawlerCanvasMonitorInstalled) {
    return;
  }

  window.__pcrawlerCanvasMonitorInstalled = true;
  window.__pcrawlerDocumentId = crypto.randomUUID();
  const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
  const originalGetImageData = CanvasRenderingContext2D.prototype.getImageData;
  const originalWebGLGetParameter = window.WebGLRenderingContext && WebGLRenderingContext.prototype.getParameter;
  const originalWebGL2GetParameter = window.WebGL2RenderingContext && WebGL2RenderingContext.prototype.getParameter;
  const startedAt = performance.now();
  const callsiteSamples = new Set();

  window.__pcrawlerEvents = window.__pcrawlerEvents || [];

  function callsiteSample(api) {
    if (window.__pcrawlerCallsiteEnabled === false || callsiteSamples.has(api)) {
      return null;
    }
    callsiteSamples.add(api);
    let frames = [];
    try {
      frames = String(new Error().stack || "").split("\n").slice(1);
    } catch (_) {
      return {status: "unavailable", measured: true};
    }
    for (const frame of frames) {
      const match = frame.match(/(?:\(|\s)(https?:\/\/[^\s)]+|file:\/\/[^\s)]+)(?::\d+){1,2}\)?\s*$/);
      if (!match) {
        continue;
      }
      let parsed;
      try {
        parsed = new URL(match[1].replace(/:\d+(?::\d+)?$/, ""));
      } catch (_) {
        continue;
      }
      if (parsed.username || parsed.password || !["http:", "https:"].includes(parsed.protocol)) {
        continue;
      }
      const current = new URL(location.href);
      const scriptUrl = `${parsed.origin}${parsed.pathname || "/"}`;
      const documentUrl = `${current.origin}${current.pathname || "/"}`;
      const relationship = parsed.origin === current.origin ? "same_origin" : "cross_origin";
      const kind = relationship === "same_origin" && scriptUrl === documentUrl ? "inline" : relationship;
      return {
        status: "measured",
        measured: true,
        kind,
        relationship,
        script_url: scriptUrl
      };
    }
    return {status: "unknown", measured: true};
  }

  function record(api, details = {}) {
    const event = {api, timestamp_ms: performance.now() - startedAt, ...details};
    let callsite;
    try {
      callsite = callsiteSample(api);
    } catch (_) {
      callsite = {status: "unavailable", measured: true};
    }
    if (callsite) {
      event.callsite_sample = callsite;
    }
    window.__pcrawlerEvents.push(event);
  }

  HTMLCanvasElement.prototype.toDataURL = function (...args) {
    record("HTMLCanvasElement.prototype.toDataURL");

    return originalToDataURL.apply(this, args);
  };

  CanvasRenderingContext2D.prototype.getImageData = function (...args) {
    record("CanvasRenderingContext2D.prototype.getImageData");

    return originalGetImageData.apply(this, args);
  };

  if (window.WebGLRenderingContext) {
    WebGLRenderingContext.prototype.getParameter = function (...args) {
      record("WebGLRenderingContext.prototype.getParameter", {parameter: args[0]});

      return originalWebGLGetParameter.apply(this, args);
    };
  }

  if (window.WebGL2RenderingContext) {
    WebGL2RenderingContext.prototype.getParameter = function (...args) {
      record("WebGL2RenderingContext.prototype.getParameter", {parameter: args[0]});

      return originalWebGL2GetParameter.apply(this, args);
    };
  }
})();
