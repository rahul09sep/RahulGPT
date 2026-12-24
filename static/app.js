const authScreen = document.querySelector("#auth-screen");
const appShell = document.querySelector("#app-shell");
const authForm = document.querySelector("#auth-form");
const userIdInput = document.querySelector("#user-id");
const phoneInput = document.querySelector("#phone-number");
const phoneField = document.querySelector("#phone-field");
const signupFields = document.querySelector("#signup-fields");
const nameInput = document.querySelector("#name");
const emailInput = document.querySelector("#email-id");
const passwordInput = document.querySelector("#password");
const authError = document.querySelector("#auth-error");
const authSubmit = document.querySelector("#auth-submit");
const loginTab = document.querySelector("#login-tab");
const registerTab = document.querySelector("#register-tab");
const userIdHelp = document.querySelector("#user-id-help");
const accountLabel = document.querySelector("#account-label");
const profileDialog = document.querySelector("#profile-dialog");
const profileForm = document.querySelector("#profile-form");
const profileNameInput = document.querySelector("#profile-name");
const profilePhoneInput = document.querySelector("#profile-phone");
const profileEmailInput = document.querySelector("#profile-email");
const profileSubmit = document.querySelector("#profile-submit");
const profileError = document.querySelector("#profile-error");
const profileClose = document.querySelector("#profile-close");
const conversation = document.querySelector("#conversation");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const conversationList = document.querySelector("#conversation-list");
const newChatButton = document.querySelector("#new-chat");
const editProfileButton = document.querySelector("#edit-profile-button");
const logoutButton = document.querySelector("#logout-button");
const sidebar = document.querySelector(".sidebar");
const mobileMenu = document.querySelector("#mobile-menu");
const sidebarBackdrop = document.querySelector("#sidebar-backdrop");

let authMode = "login";
let currentUser = null;
let chats = [];
let activeChatId = null;

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(data.error || "The server returned an error.", response.status);
  }
  return data;
}

function setAuthMode(mode) {
  authMode = mode;
  const registering = mode === "register";
  phoneField.hidden = !registering;
  signupFields.hidden = !registering;
  phoneInput.required = registering;
  nameInput.required = registering;
  emailInput.required = registering;
  userIdInput.required = !registering;
  userIdInput.placeholder = registering ? "Optional; leave blank to generate one" : "Your user ID";
  passwordInput.autocomplete = registering ? "new-password" : "current-password";
  authSubmit.textContent = registering ? "Create account" : "Sign in";
  loginTab.classList.toggle("active", !registering);
  registerTab.classList.toggle("active", registering);
  loginTab.setAttribute("aria-selected", String(!registering));
  registerTab.setAttribute("aria-selected", String(registering));
  userIdHelp.textContent = registering
    ? "Choose an unused ID, or leave blank and we’ll generate one."
    : "Enter the ID you used when creating your account.";
  authError.hidden = true;
  authError.textContent = "";
}

function showAuth(message = "") {
  currentUser = null;
  chats = [];
  activeChatId = null;
  appShell.hidden = true;
  authScreen.hidden = false;
  if (profileDialog.open) {
    profileDialog.close();
  }
  authError.textContent = message;
  authError.hidden = !message;
  setAuthMode("login");
}

function getActiveChat() {
  return chats.find((chat) => chat.id === activeChatId);
}

async function saveChats() {
  await api("/api/chats", {
    method: "POST",
    body: JSON.stringify({ chats }),
  });
}

async function enterApp(user) {
  currentUser = user;
  appShell.hidden = false;
  authScreen.hidden = true;
  updateAccountLabel();
  try {
    const data = await api("/api/chats");
    chats = Array.isArray(data.chats) ? data.chats : [];
    const savedActiveId = localStorage.getItem(`rahulgpt-active-${user.user_id}`);
    activeChatId = chats.some((chat) => chat.id === savedActiveId)
      ? savedActiveId
      : chats[0]?.id || null;
    if (!chats.length) {
      createChat(false);
      await saveChats();
    }
    renderChatList();
    renderConversation();
    if (!user.name || !user.email_id) {
      openProfileEditor();
    }
  } catch (error) {
    showAuth(error.message);
  }
}

function updateAccountLabel() {
  accountLabel.textContent = currentUser
    ? `${currentUser.name || currentUser.user_id} · phone unverified`
    : "";
}

function openProfileEditor() {
  if (!currentUser) {
    return;
  }
  profileNameInput.value = currentUser.name || "";
  profilePhoneInput.value = currentUser.phone || "";
  profileEmailInput.value = currentUser.email_id || "";
  profileError.hidden = true;
  profileError.textContent = "";
  profileDialog.showModal();
}

function createChat(persist = true) {
  const chat = {
    id: crypto.randomUUID(),
    title: "New conversation",
    messages: [],
  };
  chats.unshift(chat);
  activeChatId = chat.id;
  if (currentUser) {
    localStorage.setItem(`rahulgpt-active-${currentUser.user_id}`, activeChatId);
  }
  renderConversation();
  renderChatList();
  input.focus();
  if (persist) {
    saveChats().catch(showApiError);
  }
}

function renderChatList() {
  conversationList.innerHTML = "";
  for (const chat of chats) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `conversation-item${chat.id === activeChatId ? " active" : ""}`;
    button.textContent = chat.title;
    button.addEventListener("click", () => {
      activeChatId = chat.id;
      if (currentUser) {
        localStorage.setItem(`rahulgpt-active-${currentUser.user_id}`, activeChatId);
      }
      renderChatList();
      renderConversation();
      closeMobileSidebar();
    });
    conversationList.appendChild(button);
  }
}

function renderConversation() {
  conversation.innerHTML = "";
  const chat = getActiveChat();
  if (!chat || chat.messages.length === 0) {
    conversation.innerHTML = `
      <div class="welcome">
        <div class="welcome-mark">R</div>
        <h1>How can I help?</h1>
      </div>`;
    return;
  }

  for (const message of chat.messages) {
    appendMessage(
      message.role,
      message.content,
      message.error,
      message.sources,
      message.profile_image,
    );
  }
  conversation.scrollTop = conversation.scrollHeight;
}

function appendMessage(role, content, isError = false, sources = [], profileImage = null) {
  const welcomeElement = conversation.querySelector(".welcome");
  if (welcomeElement) {
    welcomeElement.remove();
  }

  const message = document.createElement("article");
  message.className = `message ${role}${isError ? " error" : ""}`;
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "assistant" ? "R" : "Y";

  const body = document.createElement("div");
  body.className = "message-body";
  const messageContent = document.createElement("div");
  messageContent.className = "message-content";
  messageContent.textContent = content;
  body.appendChild(messageContent);

  if (role === "assistant" && profileImage === "/rahul-sharma.jpg") {
    const image = document.createElement("img");
    image.className = "owner-profile-image";
    image.src = profileImage;
    image.alt = "Rahul Sharma";
    body.appendChild(image);
  }

  if (role === "assistant" && Array.isArray(sources) && sources.length) {
    const sourcesSection = document.createElement("section");
    sourcesSection.className = "sources";
    const heading = document.createElement("div");
    heading.className = "sources-heading";
    heading.textContent = "Sources";
    const list = document.createElement("ul");
    list.className = "source-list";
    for (const source of sources.slice(0, 6)) {
      if (!source || typeof source.title !== "string" || typeof source.url !== "string") {
        continue;
      }
      let url;
      try {
        url = new URL(source.url);
      } catch {
        continue;
      }
      if (!["http:", "https:"].includes(url.protocol)) {
        continue;
      }
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.className = "source-link";
      link.href = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = source.title || url.hostname;
      item.appendChild(link);
      list.appendChild(item);
    }
    if (list.childElementCount) {
      sourcesSection.append(heading, list);
      body.appendChild(sourcesSection);
    }
  }

  message.append(avatar, body);
  conversation.appendChild(message);
  conversation.scrollTop = conversation.scrollHeight;
  return message;
}

function resizeInput() {
  input.style.height = "38px";
  input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  input.style.lineHeight = input.scrollHeight > 38 ? "22px" : "38px";
}

function closeMobileSidebar() {
  sidebar.classList.remove("open");
  sidebarBackdrop.classList.remove("open");
}

function showApiError(error) {
  if (error instanceof ApiError && error.status === 401) {
    showAuth("Your session expired. Please sign in again.");
    return;
  }
  appendMessage("assistant", error.message || "Could not save your data.", true);
}

async function sendMessage(event) {
  event.preventDefault();
  const message = input.value.trim();
  if (!message || sendButton.disabled) {
    return;
  }

  const chat = getActiveChat();
  if (!chat) {
    return;
  }
  chat.messages.push({ role: "user", content: message });
  if (chat.title === "New conversation") {
    chat.title = message.length > 34 ? `${message.slice(0, 34)}…` : message;
  }
  input.value = "";
  resizeInput();
  sendButton.disabled = true;
  renderChatList();
  appendMessage("user", message);

  try {
    await saveChats();
    const history = chat.messages.slice(0, -1).slice(-20)
      .map((item) => ({ role: item.role, content: item.content }));
    const typing = appendMessage("assistant", "Thinking…");
    typing.classList.add("typing");

    try {
      const data = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message, history }),
      });
      typing.remove();
      const sources = Array.isArray(data.sources) ? data.sources : [];
      const profileImage = data.profile_image === "/rahul-sharma.jpg"
        ? data.profile_image
        : null;
      const assistantMessage = { role: "assistant", content: data.reply, sources };
      if (profileImage) {
        assistantMessage.profile_image = profileImage;
      }
      chat.messages.push(assistantMessage);
      appendMessage("assistant", data.reply, false, sources, profileImage);
      await saveChats();
    } catch (error) {
      typing.remove();
      if (error instanceof ApiError && error.status === 401) {
        showAuth("Your session expired. Please sign in again.");
        return;
      }
      appendMessage("assistant", error.message, true);
    }
  } catch (error) {
    showApiError(error);
  } finally {
    sendButton.disabled = false;
    input.focus();
  }
}

async function submitAuth(event) {
  event.preventDefault();
  authError.hidden = true;
  authSubmit.disabled = true;
  const endpoint = authMode === "register" ? "/api/register" : "/api/login";
  const body = {
    user_id: userIdInput.value.trim(),
    password: passwordInput.value,
  };
  if (authMode === "register") {
    body.name = nameInput.value.trim();
    body.phone_number = phoneInput.value.trim();
    body.email_id = emailInput.value.trim();
  }

  try {
    const data = await api(endpoint, {
      method: "POST",
      body: JSON.stringify(body),
    });
    userIdInput.value = data.user.user_id;
    passwordInput.value = "";
    await enterApp(data.user);
  } catch (error) {
    authError.textContent = error.message;
    authError.hidden = false;
  } finally {
    authSubmit.disabled = false;
  }
}

async function submitProfile(event) {
  event.preventDefault();
  profileError.hidden = true;
  profileSubmit.disabled = true;
  try {
    const data = await api("/api/profile", {
      method: "POST",
      body: JSON.stringify({
        name: profileNameInput.value.trim(),
        phone_number: profilePhoneInput.value.trim(),
        email_id: profileEmailInput.value.trim(),
      }),
    });
    currentUser = data.user;
    updateAccountLabel();
    profileDialog.close();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      showAuth("Your session expired. Please sign in again.");
      return;
    }
    profileError.textContent = error.message;
    profileError.hidden = false;
  } finally {
    profileSubmit.disabled = false;
  }
}

async function signOut() {
  let errorMessage = "";
  try {
    await api("/api/logout", { method: "POST", body: "{}" });
  } catch (error) {
    errorMessage = error.message;
  }
  showAuth(errorMessage);
  passwordInput.value = "";
  userIdInput.value = "";
}

loginTab.addEventListener("click", () => setAuthMode("login"));
registerTab.addEventListener("click", () => setAuthMode("register"));
authForm.addEventListener("submit", submitAuth);
profileForm.addEventListener("submit", submitProfile);
profileClose.addEventListener("click", () => profileDialog.close());
newChatButton.addEventListener("click", () => createChat());
editProfileButton.addEventListener("click", openProfileEditor);
logoutButton.addEventListener("click", signOut);
form.addEventListener("submit", sendMessage);
input.addEventListener("input", resizeInput);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});
mobileMenu.addEventListener("click", () => {
  sidebar.classList.add("open");
  sidebarBackdrop.classList.add("open");
});
sidebarBackdrop.addEventListener("click", closeMobileSidebar);

setAuthMode("login");
api("/api/me")
  .then(({ user }) => {
    if (user) {
      return enterApp(user);
    }
  })
  .catch((error) => {
    authError.textContent = error.message;
    authError.hidden = false;
  });
