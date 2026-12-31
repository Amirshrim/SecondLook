// The phone page. It shows what the server sends and sends back what he says or taps.
// All the decisions and all the math are on the server.

const LONGEST_RECORDING = 120000; // two minutes, in milliseconds

let settings; // his business, his rates, questions and examples, loaded once when the page opens
let job; // the job on the screen
let withCrane; // which price option he picked
let quoteFile; // the PDF of the quote on the screen, ready to send

const find = (id) => document.getElementById(id);
const dollars = (amount) => "$" + amount.toLocaleString("en-US");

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
function makeLine(left, right) {
  const line = make("span", "", "line");
  line.append(make("span", left), make("span", right));
  return line;
}

// Shows only these parts of the page.
function showScreen(...ids) {
  for (const section of document.querySelectorAll("main section")) {
    section.hidden = !ids.includes(section.id);
  }
  window.scrollTo(0, 0);
}

// Marks one ring of the trunk for every question that is done.
function markRings(done) {
  document.querySelectorAll(".ring").forEach((ring, position) => ring.classList.toggle("done", position < done));
}

// Shows a message at the top and scrolls to it, or hides it when there is nothing to say.
function notify(text = "", tryAgain = null) {
  find("notice").textContent = text;
  find("notice").hidden = !text;
  find("try-again").hidden = !tryAgain;
  find("try-again").onclick = tryAgain;
  if (text) window.scrollTo(0, 0);
}

// Turns the buttons off while we wait, so nothing is sent twice.
function setWaiting(isWaiting) {
  for (const button of document.querySelectorAll("button")) button.disabled = isWaiting;
}

// Reads a form into an object, with number fields as numbers.
function readForm(form) {
  const values = {};
  for (const input of form.querySelectorAll("input:not([type=file]), textarea")) {
    values[input.name] = input.type === "number" ? Number(input.value) : input.value;
  }
  return values;
}

// --- Talking to the server ---

// Sends a request. Returns the answer, or null after showing what went wrong.
// tryAgain runs if there is no connection and he taps "Try again".
async function send(method, address, body, tryAgain) {
  const isForm = body instanceof FormData;
  setWaiting(true);
  notify();
  const slowMessage = setTimeout(() => notify("Working on it. This can take a moment."), 1000);
  try {
    const response = await fetch(address, {
      method,
      headers: body && !isForm ? { "Content-Type": "application/json" } : {},
      body: isForm || !body ? body : JSON.stringify(body),
    });
    if (response.status >= 500) {
      notify("The server had a problem. What you sent may be saved, so check the Log first.");
      return null;
    }
    const answer = await response.json();
    notify();
    if (response.ok) return answer;
    notify(typeof answer.detail === "string" ? answer.detail : "Check the numbers and try again.");
  } catch {
    notify("No connection. Stay on this page and try again.", tryAgain);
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

// Sends his words: a new job from the first screen, or answers to the job on the screen.
function sendWords(words) {
  const form = new FormData();
  if (words instanceof Blob) {
    const fileType = words.type.split("/")[1].split(";")[0]; // "audio/webm;codecs=opus" becomes "webm"
    form.append("audio", words, "recording." + fileType);
  } else {
    form.append("text", words);
  }
  if (job) form.append("question", job.question.id);
  sendJob("POST", job ? `/api/jobs/${job.id}/words` : "/api/jobs", form);
}

function sendAnswers(answers) {
  return sendJob("PUT", `/api/jobs/${job.id}/answers`, { answers });
}

// --- Recording ---

// Starts recording. Tapping the same button again stops it and sends it.
async function startRecording() {
  const button = find("record-button");
  let microphone;
  try {
    microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    notify("The microphone is not available here. Type it instead.");
    return;
  }
  const recorder = new MediaRecorder(microphone);
  const pieces = [];
  recorder.ondataavailable = (event) => pieces.push(event.data);
  recorder.onstop = () => {
    clearTimeout(timer);
    setWaiting(false);
    microphone.getTracks().forEach((track) => track.stop());
    button.textContent = "Record";
    button.classList.remove("recording");
    button.onclick = startRecording;
    sendWords(new Blob(pieces, { type: recorder.mimeType }));
  };
  const timer = setTimeout(() => recorder.stop(), LONGEST_RECORDING);
  recorder.start();
  setWaiting(true); // only the record button works until he finishes
  button.disabled = false;
  button.textContent = "Recording. Tap to finish";
  button.classList.add("recording");
  button.onclick = () => recorder.stop();
}

// Shows the example buttons, when the server has no AI key. They fill in the text, and he sends it.
// "answersFor" is the tree whose questions are on the screen, or null for the first screen.
function showExamples(answersFor) {
  const examples = settings.examples.filter((example) => example.answers_for === answersFor);
  find("examples").replaceChildren(
    ...examples.map((example) =>
      makeButton("Example: " + example.title, () => {
        document.querySelector("#speak details").open = true;
        find("typed-text").value = example.text;
      }),
    ),
  );
}

// --- The screens ---

function showBusiness() {
  const form = find("business-form");
  form.elements.logo.value = "";
  if (settings.business) {
    for (const name of ["name", "phone", "valid_days", "tax_percent", "terms"]) {
      form.elements[name].value = settings.business[name];
    }
  }
  find("logo-saved").hidden = !settings.business?.logo;
  showScreen("business");
}

function showRates() {
  for (const [name, amount] of Object.entries(settings.rates)) find("rates-form").elements[name].value = amount;
  showScreen("rates");
}

function showRecord() {
  job = null;
  find("typed-text").value = "";
  showExamples(null);
  markRings(0);
  showScreen("record", "speak");
}

// Shows the right screen for where this job stands.
function showJob(newJob) {
  const sameQuestion = job?.question && job.question.id === newJob.question?.id;
  job = newJob;
  find("typed-text").value = "";
  if (job.price) return showQuote();

  if (job.question) showQuestion();
  else showPrice();

  if (job.has_unread) {
    const readAgain = () => sendJob("POST", `/api/jobs/${job.id}/read`);
    notify((job.problem || "Part of what you said was not read yet.") + " You can also tap the answers.", readAgain);
  } else if (sameQuestion) {
    notify("I didn't catch an answer to this one. Say it again or tap it.");
  }
}

function showQuestion() {
  const { id, question, answers, number, total } = job.question;
  find("question-count").textContent = total ? `Question ${number} of ${total}` : "";
  find("question-text").textContent = question;
  find("question-answers").replaceChildren(
    ...answers.map((answer) => makeButton(answer, () => sendAnswers({ [id]: answer }))),
  );
  showExamples(job.tree);
  markRings(number - 1);
  showHeard(settings.factors.filter((factor) => factor.id in job.answers));
  showScreen("question", "speak", "heard");
}

// Lists these answers with a menu to correct each one, and the words it came from.
function showHeard(factors) {
  find("heard-answers").replaceChildren(
    ...factors.map((factor) => {
      const label = make("label", factor.label);
      const menu = make("select", "");
      if (!(factor.id in job.answers)) menu.append(new Option("Not checked", ""));
      menu.append(...factor.answers.map((answer) => new Option(answer, answer)));
      const savedAnswer = job.answers[factor.id] ?? "";
      menu.value = savedAnswer;
      menu.onchange = async () => {
        const worked = await sendAnswers({ [factor.id]: menu.value });
        if (!worked) menu.value = savedAnswer; // the menu always shows what the server has
      };
      label.append(menu);
      if (job.heard_words[factor.id]) label.append(make("span", `You said: "${job.heard_words[factor.id]}"`, "small"));
      return label;
    }),
  );
}

function showPrice() {
  const hasPrice = job.options.length > 0;
  find("warnings").replaceChildren(...job.warnings.map((warning) => make("li", warning)));
  find("utility-called").hidden = hasPrice;
  find("agree-form").hidden = !hasPrice;
  find("suggestion").hidden = !hasPrice;
  markRings(document.querySelectorAll(".ring").length);
  find("options").replaceChildren(...job.options.map(makeOption));
  find("agree-form").elements.tree.value = job.tree;
  for (const name of ["customer", "customer_address", "customer_phone"]) {
    find("agree-form").elements[name].value = job[name];
  }
  if (hasPrice) chooseOption(0);
  // A removal also lists the checks nobody asked about, so nothing is hidden from him.
  showHeard(settings.factors.filter((factor) => factor.id in job.answers || job.answers.job === "Removal"));
  showScreen("price", "heard");
}

// Builds one price card: the hours line by line, what is added, and what to bring.
function makeOption(option, index) {
  const card = makeButton("", () => chooseOption(index), "option");
  if (job.options.length > 1) {
    card.append(makeLine(option.with_crane ? "With a crane" : "Without a crane", dollars(option.price)));
  }
  const rateSource = option.crew_rate === settings.rates.crew_hour ? "" : " (from your past jobs)";
  card.append(
    ...option.hour_lines.map((line) => makeLine(line.what, `${line.hours} h`)),
    makeLine(`${option.hours} h x ${dollars(option.crew_rate)}${rateSource}`, dollars(option.price - option.extras_cost)),
    ...option.extras.map((extra) => makeLine(extra.what, dollars(extra.dollars))),
  );
  if (option.bring.length > 0) card.append(make("span", "Bring: " + option.bring.join(", "), "small"));
  return card;
}

// Marks the chosen card, shows its price on the trunk, and puts it in the form, where he can change it.
function chooseOption(index) {
  const { with_crane, price, hours, days } = job.options[index];
  withCrane = with_crane;
  find("suggested-price").textContent = dollars(price);
  find("suggested-hours").textContent = `${hours} hours, about ${days === 1 ? "1 day" : `${days} days`}`;
  find("agree-form").elements.price.value = price;
  [...find("options").children].forEach((card, position) => {
    card.setAttribute("aria-pressed", position === index);
  });
}

function showQuote() {
  const isFinished = job.actual_hours !== null;
  find("quote-text").textContent = job.quote;
  find("open-quote").onclick = () => window.open(quoteAddress());
  for (const id of ["quote-text", "send-quote", "open-quote"]) find(id).hidden = !job.has_quote;
  if (job.has_quote) loadQuoteFile();
  find("change-quote").hidden = isFinished;
  find("result-form").hidden = isFinished;
  find("result-form").reset();
  find("result-form").elements.right_price.value = job.price;
  find("result-text").textContent = isFinished ? describeResult(job) : "";
  showScreen("quote");
  if (!job.has_quote && !isFinished) {
    notify("This job has no PDF yet. Tap Change the price or an answer, and agree to the price again.");
  }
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
function sendQuote() {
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
  navigator.share(quote).catch(() => {}); // he closed the menu without sending
}

const describeResult = (done) =>
  `Quoted ${done.hours} hours, took ${done.actual_hours}. Right price: ${dollars(done.right_price)}.`;

// Shows all his jobs. Tapping one opens it where he left it.
async function showLog() {
  const jobs = await send("GET", "/api/jobs", null, showLog);
  if (!jobs) return;
  const describeStatus = (saved) => {
    if (!saved.price) return "Not finished. Tap to go on.";
    return saved.actual_hours === null ? "Quoted. Tap after the job to add the real hours." : describeResult(saved);
  };
  find("log-jobs").replaceChildren(
    ...jobs.map((saved) => {
      const card = makeButton("", () => sendJob("GET", `/api/jobs/${saved.id}`));
      const name = [saved.tree || "tree", saved.customer].filter(Boolean).join(", ");
      card.append(makeLine(name, saved.price ? dollars(saved.price) : "Draft"));
      const date = new Date(saved.created_at.replace(" ", "T") + "Z"); // the server saves the time in UTC
      const day = date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
      card.append(make("span", `${day}. ${describeStatus(saved)}`, "small"));
      return card;
    }),
  );
  showScreen("log");
}

// --- Connecting the buttons and opening the page ---

const screens = { record: showRecord, log: showLog, business: showBusiness };
for (const button of document.querySelectorAll("[data-goto]")) {
  button.onclick = () => {
    notify();
    screens[button.dataset.goto]();
  };
}

find("record-button").onclick = startRecording;

find("type-form").onsubmit = (event) => {
  event.preventDefault();
  sendWords(find("typed-text").value);
};

find("business-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target;
  const tryAgain = () => form.requestSubmit();
  const business = await send("PUT", "/api/business", readForm(form), tryAgain);
  if (!business) return;
  settings.business = business;
  const logo = form.elements.logo.files[0];
  if (logo) {
    const picture = new FormData();
    picture.append("logo", logo);
    // A logo that can't be read shows a message, and he goes on without it.
    settings.business = (await send("PUT", "/api/business/logo", picture, tryAgain)) ?? business;
  }
  showRates();
};

find("rates-form").onsubmit = async (event) => {
  event.preventDefault();
  const rates = await send("PUT", "/api/rates", readForm(event.target), () => event.target.requestSubmit());
  if (!rates) return;
  settings.rates = rates;
  showRecord();
};

find("utility-called").onclick = () =>
  sendJob("PUT", `/api/jobs/${job.id}/answers`, { utility_called: true });

find("agree-form").onsubmit = (event) => {
  event.preventDefault();
  sendJob("POST", `/api/jobs/${job.id}/agree`, {
    ...readForm(event.target),
    with_crane: withCrane,
    today: new Date().toLocaleDateString("en-CA"), // written as 2026-12-31
  });
};

find("send-quote").onclick = sendQuote;

find("change-quote").onclick = () => sendAnswers({});

find("result-form").onsubmit = (event) => {
  event.preventDefault();
  sendJob("POST", `/api/jobs/${job.id}/result`, readForm(event.target));
};

// Opens the page: the first time he tells us about his business and rates, after that he can record right away.
async function openPage() {
  settings = await send("GET", "/api/start", null, openPage);
  if (!settings) return;
  if (!settings.business) showBusiness();
  else if (!settings.rates_are_set) showRates();
  else showRecord();
}

openPage();
