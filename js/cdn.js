/* ===== RAGA 瑞基 - 静态资源 CDN 重定向 =====
 * 把站内图片(PDF/DWG/压缩包的下载链接)统一指向七牛云 CDN。
 * 好处：① 绕开服务器中文文件名乱码导致的 404 ② 国内节点加速。
 * 日后换正式域名：只改下面的 CDN 常量一处即可，全站生效。
 */
(function () {
  'use strict';

  // ↓↓↓ 换正式域名时只改这一行 ↓↓↓
  var CDN = 'http://tqa982dlq.hd-bkt.clouddn.com/';
  // 正式域名（绑定 video.raga.com.cn 后改成）：
  // var CDN = 'http://video.raga.com.cn/';

  // 需要走 CDN 的资源目录前缀
  var DIRS = ['images/', 'files/', 'downloads/', 'models/'];

  function toCdn(url) {
    if (!url) return url;
    // 已经是绝对地址(http/https/协议相对)或 data/blob 的不动
    if (/^(https?:)?\/\//i.test(url) || /^(data:|blob:|javascript:|#)/i.test(url)) return url;
    // HTTPS 站点（如 raga-website.pages.dev 镜像站）不重写：
    // 七牛测试域名仅支持 HTTP，HTTPS 页面引用会被浏览器当混合内容拦截，
    // 此时直接用站点自身资源（Pages 仓库内有全套静态文件，Cloudflare CDN 本身就快）
    if (typeof location !== 'undefined' && location.protocol === 'https:') return url;
    // 去掉开头的 ./
    var u = url.replace(/^\.\//, '');
    for (var i = 0; i < DIRS.length; i++) {
      if (u.indexOf(DIRS[i]) === 0) {
        return CDN + encodeURI(u);
      }
    }
    return url;
  }

  // 暴露给页面 JS 显式调用（如 preview.html 动态设置的 iframe.src）
  window.RAGA_TO_CDN = toCdn;
  window.RAGA_CDN = CDN;

  // 重写已有元素的属性
  function rewrite(root) {
    var els = (root || document).querySelectorAll('[src], [href], [data-src], [poster]');
    for (var i = 0; i < els.length; i++) {
      ['src', 'href', 'data-src', 'poster'].forEach(function (attr) {
        var v = els[i].getAttribute(attr);
        if (v) {
          var nv = toCdn(v);
          if (nv !== v) els[i].setAttribute(attr, nv);
        }
      });
      // srcset 里的图片
      var ss = els[i].getAttribute('srcset');
      if (ss) {
        var parts = ss.split(',').map(function (p) {
          var seg = p.trim().split(/\s+/);
          seg[0] = toCdn(seg[0]);
          return seg.join(' ');
        });
        els[i].setAttribute('srcset', parts.join(', '));
      }
    }
  }

  // 立即处理一次（DOM 已解析到的部分）
  rewrite(document);

  // 监听后续动态生成的元素（downloads.html 的文件列表是 JS 渲染的）
  try {
    var obs = new MutationObserver(function (mutations) {
      var need = false;
      for (var i = 0; i < mutations.length; i++) {
        if (mutations[i].addedNodes && mutations[i].addedNodes.length) { need = true; break; }
      }
      if (need) rewrite(document);
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
    // 8 秒后停止监听，避免长期开销
    setTimeout(function () { try { obs.disconnect(); } catch (e) {} }, 8000);
  } catch (e) {}
})();
