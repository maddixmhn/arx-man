// Run the actual Computer controls without a browser or a network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const js = fs.readFileSync("arx_man/web/man.js", "utf8");
const source = js.slice(js.indexOf("  const copy ="), js.indexOf("  function computer()"));
async function test(lang) {
  let nodes, state = {kind:"folder"}, calls = [];
  const context = {
    lang, el: (tag, props) => ({tag, ...props}), put: (_, ...items) => nodes = items,
    setInterval() {}, toast: assert.fail,
    async api(route, {action}) {
      assert.equal(route, "update");
      calls.push(action);
      if (action === "enable") state.enabled = true;
      if (action === "check") state.offer = {tag:"v2.0.0", notes:"<script>test</script>"};
      if (action === "download") state.ready = true;
      if (action === "install") state.status = "restart";
      return {...state};
    }
  };
  vm.runInNewContext(source, context);
  await new Promise(resolve => setImmediate(resolve));
  const buttons = () => nodes.filter(n => n.tag === "button");
  assert.equal(buttons().length, 1);
  assert.equal(buttons()[0].textContent, lang === "en" ? "Allow daily checks on GitHub" : "اجازهٔ بررسی روزانه در گیت‌هاب");
  await buttons()[0].onclick();
  await buttons()[1].onclick();
  assert(nodes.some(n => n.dir === "ltr" && n.textContent.includes("<script>")));
  await buttons()[2].onclick();
  await buttons()[2].onclick();
  assert.deepEqual(calls, ["auto", "enable", "check", "download", "install"]);
  assert.equal(buttons().length, 0);
}
Promise.all(["en","fa"].map(test)).catch(e => { console.error(e); process.exitCode = 1; });
