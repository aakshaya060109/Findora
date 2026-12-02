
const API_URL = "http://127.0.0.1:8002";

// HTML elements
const loginForm = document.getElementById("loginForm");
const registerForm = document.getElementById("registerForm");

const loginTab = document.getElementById("loginTab");
const registerTab = document.getElementById("registerTab");

const formTitle = document.getElementById("formTitle");
const formSubtitle = document.getElementById("formSubtitle");

const messageBox = document.getElementById("message");


// ---------------- API REQUEST HELPER ----------------

async function apiRequest(endpoint, options = {}) {
    let response;

    try {
        response = await fetch(`${API_URL}${endpoint}`, options);
    } catch (error) {
        throw new Error(
            "Cannot connect to Findora server. Make sure the backend is running."
        );
    }

    let data;

    try {
        data = await response.json();
    } catch (error) {
        throw new Error("The server returned an invalid response.");
    }

    if (!response.ok) {
        throw new Error(
            data.detail || "Something went wrong. Please try again."
        );
    }

    return data;
}


// ---------------- SHOW LOGIN ----------------

function showLogin() {
    loginForm.classList.remove("hidden");
    registerForm.classList.add("hidden");

    loginTab.classList.add("active");
    registerTab.classList.remove("active");

    formTitle.textContent = "Welcome back!";
    formSubtitle.textContent = "Sign in to continue to your account.";

    clearMessage();
}


// ---------------- SHOW REGISTER ----------------

function showRegister() {
    registerForm.classList.remove("hidden");
    loginForm.classList.add("hidden");

    registerTab.classList.add("active");
    loginTab.classList.remove("active");

    formTitle.textContent = "Create your account";
    formSubtitle.textContent = "Join your campus community today.";

    clearMessage();
}


// ---------------- SHOW MESSAGE ----------------

function showMessage(text, type) {
    messageBox.textContent = text;
    messageBox.className = "message " + type;
}


// ---------------- CLEAR MESSAGE ----------------

function clearMessage() {
    messageBox.textContent = "";
    messageBox.className = "message";
}


// ---------------- REGISTER ----------------

registerForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    clearMessage();

    const fullName = document.getElementById("registerName").value.trim();
    const studentId = document.getElementById("registerStudentId").value.trim();
    const email = document.getElementById("registerEmail").value.trim();
    const password = document.getElementById("registerPassword").value;

    const button = registerForm.querySelector("button");
    const originalButtonText = button.innerHTML;

    button.disabled = true;
    button.textContent = "Creating account...";

    try {
        const data = await apiRequest("/register", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                full_name: fullName,
                student_id: studentId,
                email: email,
                password: password
            })
        });

        showMessage(
            "Account created successfully! You can now log in.",
            "success"
        );

        registerForm.reset();

        setTimeout(function() {
            showLogin();
        }, 1500);

    } catch (error) {
        showMessage(error.message, "error");

    } finally {
        button.disabled = false;
        button.innerHTML = originalButtonText;
    }
});


// ---------------- LOGIN ----------------

loginForm.addEventListener("submit", async function(event) {
    event.preventDefault();

    clearMessage();

    const email = document.getElementById("loginEmail").value.trim();
    const password = document.getElementById("loginPassword").value;

    const button = loginForm.querySelector("button");
    const originalButtonText = button.innerHTML;

    button.disabled = true;
    button.textContent = "Signing in...";

    try {
        const data = await apiRequest("/login", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                email: email,
                password: password
            })
        });

        localStorage.setItem("findora_token", data.access_token);

        const profile = await apiRequest("/me", {
            headers: {
                "Authorization": `Bearer ${data.access_token}`
            }
        });

        localStorage.setItem(
            "findora_user",
            JSON.stringify(profile)
        );

        showMessage(
            "Login successful! Opening your dashboard...",
            "success"
        );

        window.location.href = "dashboard.html";

    } catch (error) {
        localStorage.removeItem("findora_token");
        localStorage.removeItem("findora_user");

        showMessage(error.message, "error");

    } finally {
        button.disabled = false;
        button.innerHTML = originalButtonText;
    }
});
