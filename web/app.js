// The phone page. It shows what the server sends and sends back what he says or taps.
// All the decisions and all the math are on the server.

const LONGEST_RECORDING = 120000; // two minutes, in milliseconds
const PAUSE_BETWEEN_QUESTIONS = 1400; // time to see what the last answer changed, in milliseconds
const SHORTEST_THINKING = 2000; // so the thinking screen never just flashes by, in milliseconds

let settings; // his business, his rates, questions and examples, loaded once when the page opens
let job; // the job on the screen
let withCrane; // the price he picked when there are two: true, false, or undefined before he picks
let priceOnScreen = 0; // the next price counts up or down from this one
let isRecord = false; // true when he opened this job from Projects, not as the quote he works on now
let nextQuestionTimer; // opens the next question after a short pause
let quoteFile; // the PDF of the quote on the screen, ready to send

const find = (id) => document.getElementById(id);
const hoursText = (hours) => (hours === 1 ? "1 hour" : `${hours} hours`);
const dollars = (amount) => "$" + amount.toLocaleString("en-US");
const wait = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds));

// --- Small helpers ---

// Creates one piece of the page. Text is always set as plain text, never as HTML.
function make(tag, text, className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  return element;
}

// Creates a button that does something when tapped.
function makeButton(text, onTap, className = "") {
  const button = make("button", text, className);
  button.type = "button";
  button.onclick = onTap;
  return button;
}

// Creates a line with text on the left and a number on the right.
function makeLine(left, right, className = "") {
  const line = make("span", "", "line " + className);
  line.append(make("span", left), make("span", right));
  return line;
}

// Draws the trunk with this many rings done.
function makeTrunk(done) {
  const trunk = find("trunk-picture").content.firstElementChild.cloneNode(true);
  trunk.querySelectorAll(".ring").forEach((ring, position) => ring.classList.toggle("done", position < done));
  return trunk;
}

// Remembers which job is the current quote, also after he closes the page.
const currentQuote = {
  read: () => localStorage.getItem("current-quote"),
  save: (id) => localStorage.setItem("current-quote", id),
  forget: () => localStorage.removeItem("current-quote"),
};

// Shows one screen, and marks which of the two windows it belongs to.
function showScreen(id) {
  clearTimeout(nextQuestionTimer);
  const isNew = find(id).hidden;
  for (const section of document.querySelectorAll("main section")) section.hidden = section.id !== id;
  const isProjects = id === "projects" || (id === "quote" && isRecord);
  find("projects-window").setAttribute("aria-current", isProjects);
  find("quote-window").setAttribute("aria-current", !isProjects && id !== "business");
  find("new-quote").hidden = id === "home" || id === "business";
  if (isNew) window.scrollTo(0, 0);
}

// Opens a card over the page.
function openCard(id) {
  clearTimeout(nextQuestionTimer);
  find(id).showModal();
  find(id).scrollTop = 0;
}

// Shows a message at the top, or hides it when there is nothing to say.
function notify(text = "", { tryAgain = null, isGood = false } = {}) {
  find("notice").textContent = text;
  find("message").hidden = !text;
  find("message").className = isGood ? "good" : "";
  find("try-again").hidden = !tryAgain;
  find("try-again").onclick = tryAgain;
}

// Turns the buttons off while we wait, so nothing is sent twice.
function setWaiting(isWaiting) {
  for (const button of document.querySelectorAll("button")) button.disabled = isWaiting;
}

// Reads the number in a field, also when it is written like "$1,500".
const readNumber = (input) => Number(input.value.replace(/[$,\s]/g, ""));

// Writes a number in a field, with a dollar sign if it is money.
function writeNumber(input, number) {
  input.value = input.classList.contains("money") ? dollars(number) : number;
}

// Reads a form into an object, with number fields as numbers.
function readForm(form) {
  const values = {};
  for (const input of form.querySelectorAll("input:not([type=file]), textarea")) {
    values[input.name] = input.dataset.step ? readNumber(input) : input.value;
  }
  return values;
}

// Puts a minus and a plus around a number field. He can also type in it.
function addSteps(input) {
  const changeBy = (amount) => () => {
    writeNumber(input, Math.max(0, readNumber(input) + amount));
    input.dispatchEvent(new Event("change"));
  };
  const step = Number(input.dataset.step);
  const minus = makeButton("−", changeBy(-step));
  const plus = makeButton("+", changeBy(step));
  minus.ariaLabel = "Less";
  plus.ariaLabel = "More";
  const box = make("div", "", "steps");
  input.replaceWith(box);
  box.append(minus, input, plus);
}

// --- Talking to the server ---

// Sends a request. Returns the answer, or null after showing what went wrong.
// tryAgain runs if there is no connection and he taps "Try again".
async function send(method, address, body, tryAgain) {
  const isForm = body instanceof FormData;
  clearTimeout(nextQuestionTimer); // he moved on, so no question may pop up while we wait
  setWaiting(true);
  notify();
  const slowMessage = setTimeout(() => {
    if (find("thinking").hidden) notify("Working on it. This can take a moment.", { isGood: true });
  }, 1000);
  try {
    const response = await fetch(address, {
      method,
      headers: body && !isForm ? { "Content-Type": "application/json" } : {},
      body: isForm || !body ? body : JSON.stringify(body),
    });
    if (response.status >= 500) {
      notify("The server had a problem. Check Projects, because it may be saved. If not, try again.", { tryAgain });
      return null;
    }
    const answer = await response.json();
    notify();
    if (response.ok) return answer;
    if (response.status === 404) currentQuote.forget(); // this phone doesn't have that job any more
    notify(typeof answer.detail === "string" ? answer.detail : "Check the numbers and try again.");
  } catch {
    notify("No connection. Stay on this page and try again.", { tryAgain });
  } finally {
    clearTimeout(slowMessage);
    setWaiting(false);
  }
  return null;
}

// Sends something about the current job and shows the result. Returns true if it worked.
async function sendJob(method, address, body) {
  const answer = await send(method, address, body, () => sendJob(method, address, body));
  if (answer) showJob(answer);
  return answer !== null;
}

// Sends his words, spoken or typed: a new job from the first screen, or answers to the job on the screen.
function sendWords(words) {
  const form = new FormData();
  if (words instanceof Blob) {
    const fileType = words.type.split("/")[1].split(";")[0]; // "audio/webm;codecs=opus" becomes "webm"
    form.append("audio", words, "recording." + fileType);
  } else {
    form.append("text", words);
  }
  if (job) sendSpokenAnswers(form);
  else sendNewJob(form);
}

// Starts a job from his words, with the thinking screen until the answer is back.
async function sendNewJob(form) {
  showScreen("thinking");
  const [newJob] = await Promise.all([send("POST", "/api/jobs", form, () => sendNewJob(form)), wait(SHORTEST_THINKING)]);
  if (!newJob) return showScreen("home");
  find("type-form").reset(); // only now, so a failure never loses what he typed
  showJob(newJob);
  askNextSoon();
}

// Sends what he said about the open questions, and tells him if the first of them is still open.
async function sendSpokenAnswers(form) {
  const asked = job.question?.id;
  if (asked) form.set("question", asked);
  const answer = await send("POST", `/api/jobs/${job.id}/words`, form, () => sendSpokenAnswers(form));
  if (!answer) return;
  find("type-form").reset();
  showJob(answer);
  if (job.question && job.question.id === asked && !job.has_unread) {
    notify("I didn't catch an answer to the next question. Say it again or tap it.");
  } else {
    askNextSoon();
  }
}

// Sends one tapped answer, shows the row it changed, and goes on to the next question.
async function sendAnswer(id, answer) {
  const wasOpen = !(id in job.answers) || wiresStopUs(); // clearing the wires goes on to the next question too
  if (id === "crane") withCrane = undefined; // a new answer about the crane, so the server's first price counts
  if (!(await sendJob("PUT", `/api/jobs/${job.id}/answers`, { answers: { [id]: answer } }))) return;
  showChangedRow(id);
  if (wasOpen) askNextSoon();
}

// Sends how many hours a remark adds. A remark is something he mentioned that is not in our
// questions, on this job or on an earlier one.
async function sendRemarkHours(remark, hours) {
  const body = { remark_hours: { [remark.id]: hours } };
  if (!(await sendJob("PUT", `/api/jobs/${job.id}/answers`, body))) return;
  showChangedRow("remark-" + remark.id);
  if (hours && remark.last_hours === null) {
    notify("Added to your questions. I'll ask about it on your next jobs.", { isGood: true });
  }
  if (remark.hours === null) askNextSoon();
}

// Scrolls to the row that just changed and lights it up.
function showChangedRow(id) {
  const row = find("row-" + id);
  row?.classList.add("changed");
  row?.scrollIntoView({ block: "center", behavior: "smooth" });
}

// --- Recording ---

// Records until he taps Done, then sends it. Cancel stops without sending.
async function startRecording() {
  let microphone;
  setWaiting(true); // until he allows the microphone
  try {
    microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    notify("The microphone is not available here. Type it instead.");
    return;
  } finally {
    setWaiting(false);
  }
  const recorder = new MediaRecorder(microphone);
  const pieces = [];
  let isDone = false;
  const stopMeter = startMeter(microphone);
  const finish = () => {
    isDone = true;
    find("listening").close();
  };
  const timer = setTimeout(finish, LONGEST_RECORDING);
  recorder.ondataavailable = (event) => pieces.push(event.data);
  recorder.onstop = () => {
    microphone.getTracks().forEach((track) => track.stop());
    if (isDone) sendWords(new Blob(pieces, { type: recorder.mimeType }));
  };
  // Done, Cancel and the Escape key all close the card, so everything stops in one place.
  find("listening").onclose = () => {
    clearTimeout(timer);
    stopMeter();
    recorder.stop();
  };
  find("finish-recording").onclick = finish;
  recorder.start();
  notify();
  openCard("listening");
}

// Shows the seconds, and moves the bars with his voice so he sees that it hears him. Returns how to stop it.
function startMeter(microphone) {
  const started = Date.now();
  const sound = new AudioContext();
  const meter = sound.createAnalyser();
  meter.fftSize = 32; // the smallest size, which is enough for nine bars
  sound.createMediaStreamSource(microphone).connect(meter);
  const levels = new Uint8Array(meter.frequencyBinCount);
  const bars = find("sound-bars").children;
  const repeat = setInterval(() => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    find("recording-time").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    meter.getByteFrequencyData(levels); // each level is 0 to 255
    [...bars].forEach((bar, position) => (bar.style.transform = `scaleY(${0.1 + levels[position] / 280})`));
  }, 80);
  return () => {
    clearInterval(repeat);
    sound.close();
  };
}

// Shows the example buttons, when the server has no AI key.
// "answersFor" is the tree whose questions are on the screen, or null for the first screen.
function showExamples(place, answersFor) {
  const examples = settings.examples.filter((example) => example.answers_for === answersFor);
  find(place).replaceChildren(
    ...examples.map((example) =>
      makeButton("Example: " + example.title, () => {
        find("question").close();
        sendWords(example.text);
      }),
    ),
  );
}

// --- The screens ---

// Opens the window of the current quote: where he left it, or a new one.
async function showQuoteWindow() {
  isRecord = false;
  const id = currentQuote.read();
  const isOpened = id && (await sendJob("GET", `/api/jobs/${id}`));
  if (!isOpened) showHome();
  else if (job.actual_hours !== null) startNewQuote(); // that job is done
}

// Starts a new quote. The one before it stays in Projects.
function startNewQuote() {
  currentQuote.forget();
  showHome();
}

function showHome() {
  job = null;
  isRecord = false;
  showExamples("examples", null);
  showScreen("home");
}

// Shows the right screen for where this job stands.
function showJob(newJob) {
  if (job?.id !== newJob.id) {
    withCrane = undefined;
    priceOnScreen = 0;
    find("agree-form").reset(); // so the last customer never ends up on this quote
  }
  job = newJob;
  if (job.price) return showQuote();

  isRecord = false; // a job without a price is something he works on now
  currentQuote.save(job.id);
  const option = chosenOption();
  const open = job.chosen_questions.filter((id) => !(id in job.answers));
  const leftToAnswer = open.length + job.remarks.filter((remark) => remark.hours === null).length;
  const action = job.answers.job === "Trim" ? "Trim" : "Remove";
  find("job-name").textContent = `${job.answers.job ? action : "Look at"} the ${job.tree || "tree"}`;
  find("job-trunk").replaceChildren(makeTrunk(job.question ? 7 - Math.min(open.length || 7, 7) : 7));
  showLivePrice(option, leftToAnswer);
  showSaid(find("said"));
  showCraneChoice();
  showRows(option);
  find("bring").replaceChildren(...(option?.bring ?? []).map((item) => make("li", item)));
  find("bring").previousElementSibling.hidden = !option?.bring.length; // the title
  showNextStep(option, leftToAnswer);
  showScreen("job");

  if (job.has_unread) {
    const tryAgain = () => sendJob("POST", `/api/jobs/${job.id}/read`);
    notify((job.problem || "Part of what you said was not read yet.") + " You can also tap the answers.", { tryAgain });
  }
}

// The price option he picked, or the first one. There is none until the wires are cleared.
const chosenOption = () => job.options.find((option) => option.with_crane === withCrane) ?? job.options[0];

// There are wires, or he isn't sure, and he hasn't called the utility yet.
const wiresStopUs = () => "wires" in job.answers && !job.wires_cleared;

// Shows the price at the top. It counts to the new number, so he sees what his answer changed.
function showLivePrice(option, leftToAnswer) {
  const place = find("live-price");
  place.className = option ? "" : "no-price";
  if (!option) {
    let [title, reason] = ["No price yet", "It shows once we know the job and the wires."];
    if (wiresStopUs()) {
      [title, reason] =
        job.answers.wires === "Not sure"
          ? ["Check for wires first", "Then tap the wires row and answer."]
          : ["Call the utility first", "No price near live wires."];
    }
    place.textContent = title;
    find("price-status").textContent = reason;
    priceOnScreen = 0;
    return;
  }
  const rateSource = option.crew_rate === settings.rates.crew_hour ? "" : " (from your past jobs)";
  const days = option.days === 1 ? "1 day" : `${option.days} days`;
  find("price-status").textContent = leftToAnswer
    ? `So far, still changing. ${leftToAnswer} to answer.`
    : `${option.hours} hours, about ${days}, at ${dollars(option.crew_rate)} an hour${rateSource}`;
  countTo(place, option.price);
}

// Counts from the last price to the new one in half a second.
function countTo(place, price) {
  const from = priceOnScreen;
  const started = performance.now();
  priceOnScreen = price;
  const step = (now) => {
    if (priceOnScreen !== price) return; // a newer price took over
    const part = Math.min(1, Math.max(0, (now - started) / 500));
    place.textContent = dollars(Math.round(from + (price - from) * part));
    if (part < 1) requestAnimationFrame(step);
  };
  step(started + (matchMedia("(prefers-reduced-motion: reduce)").matches ? 500 : 0));
}

// Shows what he said, with the words that became answers or remarks marked.
function showSaid(place) {
  let rest = job.said.join(" ");
  const pieces = [];
  const position = (words) => rest.toLowerCase().indexOf(words.toLowerCase());
  const heard = [...Object.values(job.heard_words), ...job.remarks.map((remark) => remark.words)].sort((one, other) => position(one) - position(other));
  for (const words of heard) {
    const start = position(words);
    if (start < 0) continue; // the same words were already marked, or they were written a little differently
    pieces.push(rest.slice(0, start), make("mark", rest.slice(start, start + words.length)));
    rest = rest.slice(start + words.length);
  }
  place.hidden = job.said.length === 0;
  place.replaceChildren("“", ...pieces, rest, "”");
}

// Shows both prices side by side, once he was asked about a crane.
function showCraneChoice() {
  const hasTwo = job.options.length > 1 && "crane" in job.answers;
  find("crane-choice").hidden = !hasTwo;
  if (!hasTwo) return;
  find("crane-choice").replaceChildren(
    ...job.options.map((option) => {
      const pick = () => {
        withCrane = option.with_crane;
        showJob(job);
      };
      const button = makeButton(option.with_crane ? "With a crane" : "Without a crane", pick);
      button.append(make("strong", dollars(option.price)));
      button.setAttribute("aria-pressed", option === chosenOption());
      return button;
    }),
  );
}

// Lists every answer under its group. A removal also lists the checks nobody asked about, so nothing is hidden.
function showRows(option) {
  const isListed = ({ id }) =>
    id in job.answers || job.chosen_questions.includes(id) || id === "job" || job.answers.job === "Removal";
  const listed = settings.factors.filter(isListed);
  const titles = new Set(listed.map((factor) => factor.group));
  find("rows").replaceChildren(
    ...[...titles].flatMap((title) => {
      const list = make("div", "", "rows");
      list.append(...listed.filter((factor) => factor.group === title).map((factor) => makeRow(factor, option)));
      return [make("h2", title), list];
    }),
  );
  if (job.remarks.length) {
    const list = make("div", "", "rows");
    list.append(...job.remarks.map((remark) => makeRemarkRow(remark, option)));
    find("rows").append(make("h2", "Your own questions"), list);
  }
  const learned = option?.hours_by_question.past_jobs;
  if (learned) {
    const change = `${hoursText(Math.abs(learned))} ${learned > 0 ? "added" : "less"}`;
    const reason = `your past jobs like this took ${learned > 0 ? "longer" : "less time"}`;
    find("rows").append(makeLine(`${change}: ${reason}`, addedMoney(learned * option.crew_rate), "learned"));
  }
}

const addedMoney = (amount) => (amount < 0 ? "−" : "+") + dollars(Math.abs(Math.round(amount)));

// Builds one row: the answer, what it adds to the price, and its warning. Tapping it opens the question.
function makeRow(factor, option) {
  const answer = job.answers[factor.id];
  const isOpen = !answer && (factor.id === "job" || job.chosen_questions.includes(factor.id));
  const hours = option?.hours_by_question[factor.id];
  const extra = option?.extras[factor.id];
  const row = makeButton("", () => openQuestion(factor), isOpen ? "row open" : "row");
  row.id = "row-" + factor.id;

  let money = "";
  if (hours) money = addedMoney(hours * option.crew_rate);
  if (extra) money = addedMoney(extra);
  row.append(makeLine(factor.label, isOpen ? "Answer" : money));

  let detail = answer ?? (isOpen ? "You didn't say" : 'Not checked, so it counts as "Not sure"');
  if (option && answer && !hours && factor.add_hours?.[answer]) {
    detail += factor.id === "under" ? ". The crane handles it" : ". Drag and access share the work, so only the longer one counts";
  }
  row.append(make("span", detail, "small"));
  if (job.warnings[factor.id]) row.append(make("span", job.warnings[factor.id], "warning"));
  return row;
}

const describeRemark = ({ hours }) =>
  hours === null ? "You didn't say" : hours ? `Adds ${hoursText(hours)}` : "Adds nothing";

// Builds the row of one remark, in his own words. Tapping it asks how many hours it adds.
function makeRemarkRow(remark, option) {
  const isOpen = remark.hours === null;
  const row = makeButton("", () => openRemark(remark), isOpen ? "row open" : "row");
  row.id = "row-remark-" + remark.id;
  const money = option && remark.hours ? addedMoney(remark.hours * option.crew_rate) : "";
  row.append(makeLine(remark.words, isOpen ? "Answer" : money), make("span", describeRemark(remark), "small"));
  return row;
}

// The first remark he hasn't answered, once all the questions are done.
const nextRemark = () => (job.question ? undefined : job.remarks.find((remark) => remark.hours === null));

// Sets the big button at the bottom to the one thing he should do next.
function showNextStep(option, leftToAnswer) {
  const button = find("next-step");
  button.classList.toggle("ready", Boolean(option) && !job.question && !nextRemark());
  if (job.answers.wires === "Not sure" && wiresStopUs()) {
    button.textContent = "I checked for wires";
    button.onclick = () => openQuestion(settings.factors.find((factor) => factor.id === "wires"));
  } else if (wiresStopUs()) {
    button.textContent = "I called the utility";
    button.onclick = async () => {
      if (await sendJob("PUT", `/api/jobs/${job.id}/answers`, { utility_called: true })) askNextSoon();
    };
  } else if (job.question) {
    button.textContent = leftToAnswer ? `Answer ${leftToAnswer} more` : "Answer";
    button.onclick = () => openQuestion(job.question);
  } else if (nextRemark()) {
    button.textContent = `Answer ${leftToAnswer} more`;
    button.onclick = () => openRemark(nextRemark());
  } else {
    button.textContent = `Looks right, ${dollars(option.price)}`;
    button.onclick = openAgree;
  }
}

// Opens the next question or remark after a short pause, unless something else needs him first.
function askNextSoon() {
  clearTimeout(nextQuestionTimer);
  const next = job.question ?? nextRemark();
  if (!next || job.has_unread || wiresStopUs()) return;
  const open = job.question ? openQuestion : openRemark;
  nextQuestionTimer = setTimeout(() => open(next), PAUSE_BETWEEN_QUESTIONS);
}

// Opens one question over the job: the next one, or one he wants to correct.
function openQuestion({ id, question, answers }) {
  const isNext = id === job.question?.id;
  const heard = job.heard_words[id];
  const { number, total } = job.question ?? {};
  find("question-count").textContent = isNext && total ? `Question ${number} of ${total}` : "";
  find("question-text").textContent = question;
  find("question-heard").textContent = heard ? `You said: "${heard}"` : "";
  find("question-answers").replaceChildren(
    ...answers.map((answer) => {
      const tap = () => {
        find("question").close();
        sendAnswer(id, answer);
      };
      const button = makeButton(answer, tap);
      button.setAttribute("aria-pressed", job.answers[id] === answer);
      return button;
    }),
  );
  showExamples("question-examples", job.tree);
  for (const element of find("question").querySelectorAll("[data-record], [data-type], #question-examples")) {
    element.hidden = !isNext; // a correction is one tap
  }
  openCard("question");
}

// Asks how many hours a remark adds. For a new one we suggest no number, because nothing in our table covers it.
// For one from an earlier job we suggest what he added last time.
function openRemark(remark) {
  const answer = (hours) => {
    find("remark").close();
    sendRemarkHours(remark, hours);
  };
  const field = find("remark-form").elements.hours;
  find("remark-words").textContent = `"${remark.words}"`;
  const isKnown = remark.last_hours !== null;
  find("remark-source").textContent = isKnown ? "From your own questions" : "You also mentioned";
  find("remark-question").textContent = isKnown
    ? `Is it here too? Last time you added ${hoursText(remark.last_hours)}.`
    : "This isn't in the price. How many hours does it add?";
  field.value = remark.hours || remark.last_hours || "";
  find("remark-form").onsubmit = (event) => {
    event.preventDefault();
    answer(readNumber(field));
  };
  find("skip-remark").onclick = () => answer(0);
  find("remove-remark").hidden = !isKnown;
  find("remove-remark").onclick = async () => {
    find("remark").close();
    if (await sendJob("DELETE", `/api/jobs/${job.id}/remarks/${remark.id}`)) askNextSoon();
  };
  openCard("remark");
}

// Opens the card where he decides the price and says who the quote is for.
function openAgree() {
  const fields = find("agree-form").elements;
  const calculated = chosenOption().price;
  writeNumber(fields.price, calculated);
  for (const name of ["tree", "customer", "customer_address", "customer_phone"]) fields[name].value ||= job[name];
  const describeDifference = () => {
    const difference = readNumber(fields.price) - calculated;
    find("price-difference").textContent = difference
      ? `${dollars(Math.abs(difference))} ${difference > 0 ? "above" : "below"} what I calculated.`
      : "This is what I calculated.";
  };
  fields.price.onchange = describeDifference;
  describeDifference();
  openCard("agree");
}

// Shows the quote as a sheet of paper. The lines are the message that goes with the PDF.
function showQuote() {
  const isFinished = job.actual_hours !== null;
  showBrand(settings.business);
  find("quote-customer").textContent = [job.customer, job.customer_address, job.customer_phone].filter(Boolean).join("\n");
  const lines = (job.quote ?? "").split("\n").slice(0, -1); // the last line is his name and phone, already at the top
  find("quote-lines").replaceChildren(
    ...lines.map((line) => {
      const [what, amount] = line.split(": ");
      const isTotal = line === lines.findLast((other) => other.includes(": $")); // with sales tax, this is the full price
      return amount ? makeLine(what, amount, isTotal ? "total" : "") : make("p", line);
    }),
  );
  find("shared").hidden = true;
  find("open-quote").onclick = () => window.open(quoteAddress());
  for (const id of ["send-quote", "open-quote"]) find(id).hidden = !job.has_quote;
  find("quote").querySelector(".paper").hidden = !job.has_quote;
  if (job.has_quote) loadQuoteFile();
  find("change-quote").hidden = isFinished;
  find("how-did-it-go").hidden = isFinished;
  find("quote-title").textContent = isRecord ? describeName(job) : "Quote for the customer";
  find("record").hidden = !isRecord;
  if (isRecord) showRecord();
  showScreen("quote");
  if (!job.has_quote && !isFinished) {
    notify("This job has no PDF yet. Tap Change the price or an answer, and agree to the price again.");
  }
}

// Saves how the job went, and shows it with the other projects.
async function saveResult(id, result) {
  const finished = await send("POST", `/api/jobs/${id}/result`, result, () => saveResult(id, result));
  if (!finished) return;
  if (currentQuote.read() === String(id)) currentQuote.forget(); // it is done, so the next quote is a new one
  if (await showProjects()) {
    notify("Saved. Your next price for a job like this one learns from it.", { isGood: true });
  }
}

// Shows everything that was saved about a project: how it went, his words and his answers.
function showRecord() {
  const afterTheJob = (value) => (job.actual_hours === null ? "Not filled in yet" : value);
  find("record-result").replaceChildren(
    makeLine("Date", describeDay(job)),
    makeLine("Your price", dollars(job.price)),
    makeLine("The right price", afterTheJob(dollars(job.right_price ?? 0))),
    makeLine("Hours I expected", job.hours),
    makeLine("Hours it took", afterTheJob(job.actual_hours)),
  );
  showSaid(find("record-said"));
  find("record-said").previousElementSibling.hidden = job.said.length === 0; // the title
  const answered = settings.factors.filter((factor) => factor.id in job.answers);
  find("record-answers").replaceChildren(
    ...answered.map((factor) => makeLine(factor.label, job.answers[factor.id])),
    ...job.remarks.map((remark) => makeLine(remark.words, describeRemark(remark))),
  );
}

const quoteAddress = () => `/api/jobs/${job.id}/quote.pdf`;

// Loads the PDF in advance, because a phone lets us open its share menu only right after a tap.
async function loadQuoteFile() {
  const quotedJob = job;
  quoteFile = null;
  const response = await fetch(quoteAddress()).catch(() => null);
  const pdf = response?.ok ? await response.blob() : null;
  // He may have opened another job while this one loaded. A customer must never get someone else's quote.
  if (pdf && job === quotedJob) quoteFile = new File([pdf], "Quote.pdf", { type: "application/pdf" });
}

// Opens the phone's share menu with the PDF and the message, so he picks texting, email or another app.
async function sendQuote() {
  if (!quoteFile) {
    notify("The PDF is still loading. Tap Send again in a moment.");
    loadQuoteFile();
    return;
  }
  const quote = { files: [quoteFile], text: job.quote };
  if (!navigator.canShare?.(quote)) {
    notify("This browser can't send files. Tap See the PDF, and send it from there.");
    return;
  }
  const sharedJob = job;
  const wasShared = await navigator.share(quote).then(() => true, () => false); // false: he closed the menu
  if (wasShared && job === sharedJob) find("shared").hidden = false;
}

const describeResult = (done) =>
  `Quoted ${done.hours} hours, took ${done.actual_hours}. Right price: ${dollars(done.right_price)}.`;

const describeName = (saved) => [saved.customer, saved.tree || "tree"].filter(Boolean).join(", ");

// Writes the day a job was saved, such as "Dec 31". The server saves the time in UTC.
function describeDay(saved) {
  const date = new Date(saved.created_at.replace(" ", "T") + "Z");
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

// Opens the window with every project. Returns true if it worked.
async function showProjects() {
  const jobs = await send("GET", "/api/jobs", null, showProjects);
  if (!jobs) return false;
  find("project-cards").replaceChildren(...jobs.map(makeProjectCard));
  showScreen("projects");
  return true;
}

// Builds one project. A draft opens in the quote window, and the others open as a record. The rings show how far it got: draft, quoted, finished.
function makeProjectCard(saved) {
  const isFinished = saved.actual_hours !== null;
  let status = "Not finished. Tap to go on.";
  if (saved.price) status = "Quoted. How did it go?";
  if (isFinished) status = describeResult(saved);
  const open = () => {
    isRecord = true;
    sendJob("GET", `/api/jobs/${saved.id}`);
  };
  const card = makeButton("", open);
  const text = make("span", "");
  text.append(
    makeLine(describeName(saved), saved.price ? dollars(saved.price) : "Draft"),
    make("span", describeDay(saved), "small"),
    make("span", status, isFinished ? "small" : "warning"),
  );
  card.append(makeTrunk(isFinished ? 7 : saved.price ? 4 : 1), text);
  return card;
}

// --- His business ---

// Fills the top of the quote, on the quote itself and in the preview.
function showBrand(business) {
  const file = find("logo").files[0];
  const logo = file ? URL.createObjectURL(file) : business?.logo && "/api/business/logo";
  for (const place of document.querySelectorAll("[data-brand]")) {
    const text = make("div", "");
    text.append(make("strong", business?.name || "Your business"), make("span", business?.phone || "Your phone"));
    place.replaceChildren(text);
    if (logo) {
      const picture = make("img", "");
      picture.src = logo;
      picture.alt = "Your logo";
      place.prepend(picture);
    }
  }
}

function showBusiness() {
  const form = find("business-form");
  form.elements.logo.value = "";
  for (const [name, value] of Object.entries({ ...settings.business, ...settings.rates })) {
    if (name === "logo") continue; // the browser doesn't let us fill in a file
    const input = form.elements[name];
    if (input.dataset.step) writeNumber(input, value);
    else input.value = value;
  }
  showBrand(settings.business);
  showScreen("business");
}

// Saves his business, then his rates, then his logo.
async function saveBusiness() {
  const form = find("business-form");
  const values = readForm(form);
  const business = await send("PUT", "/api/business", values, saveBusiness);
  if (!business) return;
  settings.business = business;
  const rates = await send("PUT", "/api/rates", values, saveBusiness);
  if (!rates) return;
  settings.rates = rates;
  const logo = form.elements.logo.files[0];
  if (logo) saveLogo(logo);
  else finishBusiness();
}

// Sends the logo. If it can't be read, the field is emptied, so he can save without it.
async function saveLogo(logo) {
  const picture = new FormData();
  picture.append("logo", logo);
  const business = await send("PUT", "/api/business/logo", picture, () => saveLogo(logo));
  find("logo").value = "";
  if (business) settings.business = business;
  showBrand(settings.business);
  if (business) finishBusiness();
}

async function finishBusiness() {
  await showQuoteWindow();
  notify("Saved. Your next quote uses it.", { isGood: true });
}

// --- Connecting the buttons and opening the page ---

for (const place of document.querySelectorAll("[data-trunk]")) place.append(makeTrunk(Number(place.dataset.trunk)));
for (const input of document.querySelectorAll("[data-step]")) addSteps(input);

// Money that he typed gets its dollar sign and comma.
for (const input of document.querySelectorAll(".money")) {
  input.addEventListener("change", () => writeNumber(input, readNumber(input) || 0));
}

const screens = {
  "quote-window": showQuoteWindow,
  "projects-window": showProjects,
  "new-quote": startNewQuote,
  "open-business": showBusiness,
};
for (const [id, open] of Object.entries(screens)) {
  find(id).onclick = () => {
    notify();
    open();
  };
}

for (const button of document.querySelectorAll("[data-close]")) {
  button.onclick = () => button.closest("dialog").close();
}

for (const button of document.querySelectorAll("[data-record]")) {
  button.onclick = () => {
    find("question").close();
    startRecording();
  };
}

for (const button of document.querySelectorAll("[data-type]")) {
  button.onclick = () => {
    find("question").close();
    openCard("typing");
  };
}

find("type-form").onsubmit = (event) => {
  event.preventDefault();
  find("typing").close();
  sendWords(readForm(event.target).text);
};

find("business-form").oninput = (event) =>
  showBrand({ ...settings.business, ...readForm(event.currentTarget) });

find("business-form").onsubmit = (event) => {
  event.preventDefault();
  saveBusiness();
};

find("agree-form").onsubmit = (event) => {
  event.preventDefault();
  find("agree").close();
  const agreed = {
    ...readForm(event.target),
    with_crane: chosenOption().with_crane,
    today: new Date().toLocaleDateString("en-CA"), // written as 2026-12-31
  };
  sendJob("POST", `/api/jobs/${job.id}/agree`, agreed);
};

find("send-quote").onclick = sendQuote;

find("change-quote").onclick = () => sendJob("PUT", `/api/jobs/${job.id}/answers`, { answers: {} });

find("how-did-it-go").onclick = () => {
  const fields = find("result-form").elements;
  writeNumber(fields.actual_hours, job.hours);
  writeNumber(fields.right_price, job.price);
  openCard("result");
};

find("result-form").onsubmit = (event) => {
  event.preventDefault();
  find("result").close();
  saveResult(job.id, readForm(event.target));
};

// Opens the page: the first time he tells us about his business and rates, after that he goes on with his quote.
async function openPage() {
  settings = await send("GET", "/api/start", null, openPage);
  if (!settings) return;
  if (settings.business && settings.rates_are_set) showQuoteWindow();
  else showBusiness();
}

openPage();
