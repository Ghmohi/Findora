document.addEventListener("DOMContentLoaded", function () {
    // Mobile navigation toggle
    const navToggle = document.getElementById("navToggle");
    const navMenu = document.getElementById("navMenu");
    if (navToggle && navMenu) {
        navToggle.addEventListener("click", function () {
            const isOpen = navMenu.classList.toggle("open");
            navToggle.setAttribute("aria-expanded", String(isOpen));
        });
    }

    // Dismissible flash messages
    document.querySelectorAll(".flash-close").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const msg = btn.closest(".flash-message");
            if (msg) {
                msg.remove();
            }
        });
    });

    // Confirmation prompts for destructive forms
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const message = form.getAttribute("data-confirm");
            if (message && !window.confirm(message)) {
                event.preventDefault();
            }
        });
    });

    // Image upload validation & preview on report/edit item form
    const imageInput = document.getElementById("itemImageInput");
    const imagePreviewBox = document.getElementById("imagePreviewBox");
    const imagePreviewImg = document.getElementById("imagePreviewImg");
    const imageErrorText = document.getElementById("imageErrorText");

    if (imageInput) {
        imageInput.addEventListener("change", function () {
            if (imageErrorText) {
                imageErrorText.textContent = "";
            }
            const file = imageInput.files && imageInput.files[0];
            if (!file) {
                if (imagePreviewBox) {
                    imagePreviewBox.style.display = "none";
                }
                return;
            }

            const allowedTypes = ["image/png", "image/jpeg", "image/gif", "image/webp"];
            const maxBytes = 5 * 1024 * 1024;

            if (!allowedTypes.includes(file.type)) {
                if (imageErrorText) {
                    imageErrorText.textContent = "Only PNG, JPG, JPEG, GIF, or WEBP images are allowed.";
                }
                imageInput.value = "";
                if (imagePreviewBox) {
                    imagePreviewBox.style.display = "none";
                }
                return;
            }

            if (file.size > maxBytes) {
                if (imageErrorText) {
                    imageErrorText.textContent = "Image exceeds the 5 MB maximum limit.";
                }
                imageInput.value = "";
                if (imagePreviewBox) {
                    imagePreviewBox.style.display = "none";
                }
                return;
            }

            if (imagePreviewBox && imagePreviewImg) {
                const reader = new FileReader();
                reader.onload = function (e) {
                    imagePreviewImg.src = e.target.result;
                    imagePreviewBox.style.display = "block";
                };
                reader.readAsDataURL(file);
            }
        });
    }

    // Live character counter for claim explanation
    const claimDesc = document.getElementById("claimDescription");
    const claimCounter = document.getElementById("claimCharCount");
    if (claimDesc && claimCounter) {
        const updateCount = function () {
            const len = claimDesc.value.trim().length;
            claimCounter.textContent = len + " / 15 minimum characters";
            claimCounter.style.color = len >= 15 ? "var(--success)" : "var(--muted)";
        };
        claimDesc.addEventListener("input", updateCount);
        updateCount();
    }
});
