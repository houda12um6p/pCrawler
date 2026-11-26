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

  window.__pcrawlerEvents = window.__pcrawlerEvents || [];

  HTMLCanvasElement.prototype.toDataURL = function (...args) {
    window.__pcrawlerEvents.push({
      api: "HTMLCanvasElement.prototype.toDataURL",
      timestamp_ms: performance.now() - startedAt
    });

    return originalToDataURL.apply(this, args);
  };

  CanvasRenderingContext2D.prototype.getImageData = function (...args) {
    window.__pcrawlerEvents.push({
      api: "CanvasRenderingContext2D.prototype.getImageData",
      timestamp_ms: performance.now() - startedAt
    });

    return originalGetImageData.apply(this, args);
  };

  if (window.WebGLRenderingContext) {
    WebGLRenderingContext.prototype.getParameter = function (...args) {
      window.__pcrawlerEvents.push({
        api: "WebGLRenderingContext.prototype.getParameter",
        timestamp_ms: performance.now() - startedAt,
        parameter: args[0]
      });

      return originalWebGLGetParameter.apply(this, args);
    };
  }

  if (window.WebGL2RenderingContext) {
    WebGL2RenderingContext.prototype.getParameter = function (...args) {
      window.__pcrawlerEvents.push({
        api: "WebGL2RenderingContext.prototype.getParameter",
        timestamp_ms: performance.now() - startedAt,
        parameter: args[0]
      });

      return originalWebGL2GetParameter.apply(this, args);
    };
  }
})();
