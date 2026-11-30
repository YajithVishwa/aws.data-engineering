(function () {
  var root = document.documentElement;
  var key = 'retailflow-theme';
  var button = document.getElementById('theme');
  if (button) {
    button.addEventListener('click', function () {
      var current = root.getAttribute('data-theme') ||
        (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
      var next = current === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem(key, next); } catch (e) {}
    });
  }

  var filters = document.querySelectorAll('.filter');
  var labs = document.querySelectorAll('.lab');
  filters.forEach(function (filter) {
    filter.addEventListener('click', function () {
      var tag = filter.getAttribute('data-filter');
      filters.forEach(function (b) { b.setAttribute('aria-pressed', b === filter ? 'true' : 'false'); });
      labs.forEach(function (lab) {
        lab.hidden = tag !== 'all' && lab.getAttribute('data-tags').split(' ').indexOf(tag) === -1;
      });
    });
  });

  var side = document.querySelector('.side');
  if (side && window.matchMedia('(max-width: 960px)').matches) side.removeAttribute('open');

  var script = document.querySelector('script[src$="assets/site.js"]');
  var base = script ? script.getAttribute('src').replace('assets/site.js', '') : '';
  var data = window.RF_TREE;
  if (!data) return;

  function buildTree(files) {
    var tree = { dirs: {}, files: [] };
    files.forEach(function (path) {
      var parts = path.split('/');
      var node = tree;
      for (var i = 0; i < parts.length - 1; i++) {
        node = node.dirs[parts[i]] = node.dirs[parts[i]] || { dirs: {}, files: [] };
      }
      node.files.push(path);
    });
    return tree;
  }

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text) node.textContent = text;
    return node;
  }

  function fileLink(path, label, current) {
    var a = el('a', { href: base + 'code/' + path + '.html', title: path }, label);
    if (path === current) a.setAttribute('aria-current', 'page');
    return a;
  }

  function render(node, prefix, depth, opts) {
    var ul = el('ul');
    Object.keys(node.dirs).sort().forEach(function (name) {
      var path = prefix + name + '/';
      var details = el('details', { 'data-path': path });
      var open = opts.current.indexOf(path) === 0 || opts.target.indexOf(path) === 0 || (opts.openTop && depth === 0);
      if (open) details.setAttribute('open', '');
      if (path === opts.target) details.className = 'target';
      details.appendChild(el('summary', null, name));
      details.appendChild(render(node.dirs[name], path, depth + 1, opts));
      var li = el('li');
      li.appendChild(details);
      ul.appendChild(li);
    });
    node.files.sort().forEach(function (path) {
      var li = el('li');
      li.appendChild(fileLink(path, path.split('/').pop(), opts.current));
      ul.appendChild(li);
    });
    return ul;
  }

  var tree = buildTree(data.files);
  document.querySelectorAll('.tree').forEach(function (box) {
    var current = box.getAttribute('data-current') || '';
    var openTop = box.classList.contains('open-all');
    var container = box.closest('nav, section') || box.parentNode;
    var input = container.querySelector('.tree-filter');

    function draw() {
      var target = decodeURIComponent(location.hash.replace(/^#/, ''));
      var opts = { current: current, target: target, openTop: openTop };
      var q = input ? input.value.trim().toLowerCase() : '';
      box.textContent = '';
      if (!q) {
        box.appendChild(render(tree, '', 0, opts));
        return;
      }
      var hits = data.files.filter(function (p) { return p.toLowerCase().indexOf(q) !== -1; });
      if (!hits.length) {
        box.appendChild(el('div', { class: 'empty' }, 'No files match.'));
        return;
      }
      var ul = el('ul');
      hits.forEach(function (path) {
        var li = el('li');
        li.appendChild(fileLink(path, path, current));
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }

    draw();
    if (input) input.addEventListener('input', draw);
    window.addEventListener('hashchange', function () {
      draw();
      var hit = box.querySelector('details.target');
      if (hit) hit.scrollIntoView({ block: 'start' });
    });

    var active = box.querySelector('a[aria-current="page"]');
    var scroller = box.closest('.side');
    if (active && scroller) scroller.scrollTop = Math.max(0, active.offsetTop - scroller.clientHeight / 2);
    var hit = box.querySelector('details.target');
    if (hit) hit.scrollIntoView({ block: 'start' });
  });
})();
