/* 教材继承原章节进度；项目和导读用各自的 ID，不覆盖旧作业记录。 */
(function (root) {
  "use strict";
  var key = "py-learn:handbook:v1";
  var completed = new Set();
  var listeners = new Set();
  try {
    var saved = JSON.parse(localStorage.getItem(key));
    if (Array.isArray(saved)) {
      completed = new Set(saved);
    } else {
      var course = JSON.parse(localStorage.getItem("py-learn:learner-state:v1"));
      var guides = JSON.parse(localStorage.getItem("py-learn:labs:v1"));
      if (Array.isArray(course?.completedChapters)) completed = new Set(course.completedChapters);
      if (Array.isArray(guides)) guides.forEach(id => completed.add(id.replace(/^ch/, "guide")));
    }
  } catch (e) { /* 禁用存储时仍允许在本页勾选。 */ }

  root.PYLearnState = {
    subscribeProgress: function (listener) { listeners.add(listener); },
    isComplete: function (id) { return completed.has(id); },
    setChapterComplete: function (id, done) {
      if (done) completed.add(id);
      else completed.delete(id);
      try { localStorage.setItem(key, JSON.stringify(Array.from(completed))); }
      catch (e) { /* 本页状态仍有效。 */ }
      listeners.forEach(function (listener) { listener(); });
    },
  };
})(globalThis);
