const loginForm = document.querySelector("#login-form");
const message = document.querySelector("#login-message");

async function checkExistingSession() {
    try {
        const response = await fetch("/api/session");
        const data = await response.json();
        if (data.authenticated) {
            window.location.href = "/admin";
        }
    } catch {
        message.textContent = "";
    }
}

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.textContent = "";

    const submitButton = loginForm.querySelector("button[type='submit']");
    submitButton.disabled = true;
    submitButton.textContent = "Logging in";

    try {
        const formData = new FormData(loginForm);
        const response = await fetch("/api/login", {
            method: "POST",
            body: new URLSearchParams(formData),
        });
        const data = await response.json();
        if (!response.ok) {
            message.textContent = data.error || "Login failed";
            return;
        }
        window.location.href = data.redirect || "/admin";
    } catch {
        message.textContent = "Unable to reach CMS server";
    } finally {
        submitButton.disabled = false;
        submitButton.textContent = "Login";
    }
});

checkExistingSession();
