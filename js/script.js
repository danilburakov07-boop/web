const coverPhoto = document.querySelector('#cover-photo');
const photoPreview = document.querySelector('#photo-preview');

if (coverPhoto && photoPreview) {
    coverPhoto.addEventListener('change', () => {
        const file = coverPhoto.files[0];
        if (!file) return;

        photoPreview.src = URL.createObjectURL(file);
        photoPreview.style.display = 'block';
    });
}

const ingredientList = document.querySelector('#ingredient-list');
const addIngredient = document.querySelector('#add-ingredient');

if (ingredientList && addIngredient) {
    addIngredient.addEventListener('click', () => {
        const row = document.createElement('div');
        row.className = 'ingredient-row';
        row.innerHTML = `
            <input type="text" placeholder="Amount" aria-label="Ingredient amount">
            <input type="text" placeholder="Ingredient name" aria-label="Ingredient name">
            <button type="button" class="remove-row" aria-label="Remove">×</button>
        `;
        ingredientList.appendChild(row);
    });

    ingredientList.addEventListener('click', (event) => {
        if (event.target.classList.contains('remove-row')) {
            event.target.closest('.ingredient-row').remove();
        }
    });
}

const stepList = document.querySelector('#step-list');
const addStep = document.querySelector('#add-step');

if (stepList && addStep) {
    addStep.addEventListener('click', () => {
        const number = stepList.querySelectorAll('.step-row').length + 1;
        const row = document.createElement('label');
        row.className = 'step-row';
        row.innerHTML = `
            <span>Step ${number}</span>
            <textarea placeholder="Describe this step..."></textarea>
        `;
        stepList.appendChild(row);
    });
}

{
    const loginForm = document.querySelector('[data-auth-form="login"]');
    const registerForm = document.querySelector('[data-auth-form="register"]');

    function showAuthError(form, message) {
        const error = form.querySelector('.auth-error');
        if (!error) return;
        error.textContent = message;
        error.hidden = false;
    }

    function clearAuthError(form) {
        const error = form.querySelector('.auth-error');
        if (!error) return;
        error.textContent = '';
        error.hidden = true;
    }

    function isValidEmail(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }

    async function sendAuthRequest(path, data) {
        const response = await fetch(path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        });

        let result = {};
        try {
            result = await response.json();
        } catch (error) {
            throw new Error('Start the Foodie server with py server.py and open http://127.0.0.1:8000.');
        }

        if (!response.ok) {
            throw new Error(result.error || 'The request could not be completed.');
        }
        return result;
    }

    if (loginForm) {
        loginForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            clearAuthError(loginForm);

            const email = loginForm.elements.email.value.trim().toLowerCase();
            const password = loginForm.elements.password.value;
            if (!isValidEmail(email)) {
                showAuthError(loginForm, 'Enter a valid email address.');
                loginForm.elements.email.focus();
                return;
            }
            if (!password) {
                showAuthError(loginForm, 'Enter your password.');
                loginForm.elements.password.focus();
                return;
            }

            const submitButton = loginForm.querySelector('button[type="submit"]');
            if (submitButton) submitButton.disabled = true;
            try {
                await sendAuthRequest('/api/login', {
                    email,
                    password,
                    remember_me: loginForm.elements.checkbox.checked
                });
                const nextPage = new URLSearchParams(window.location.search).get('next');
                window.location.href = nextPage === 'product.html' ? 'product.html' : 'profile.html';
            } catch (error) {
                const message = error instanceof TypeError
                    ? 'Could not reach the Foodie server. Start it with py server.py.'
                    : error.message;
                showAuthError(loginForm, message || 'Could not sign in. Please try again.');
            } finally {
                if (submitButton) submitButton.disabled = false;
            }
        });
    }

    if (registerForm) {
        registerForm.addEventListener('submit', async (event) => {
            event.preventDefault();
            clearAuthError(registerForm);

            const fullName = registerForm.elements.full_name.value.trim();
            const email = registerForm.elements.email.value.trim().toLowerCase();
            const password = registerForm.elements.password.value;
            const confirmPassword = registerForm.elements.confirm_password.value;

            if (!fullName) {
                showAuthError(registerForm, 'Enter your full name.');
                registerForm.elements.full_name.focus();
                return;
            }
            if (!isValidEmail(email)) {
                showAuthError(registerForm, 'Enter a valid email address.');
                registerForm.elements.email.focus();
                return;
            }
            if (password.length < 8 || !/\d/.test(password)) {
                showAuthError(registerForm, 'Use at least 8 characters and include one number.');
                registerForm.elements.password.focus();
                return;
            }
            if (password !== confirmPassword) {
                showAuthError(registerForm, 'Passwords do not match.');
                registerForm.elements.confirm_password.focus();
                return;
            }
            if (!registerForm.elements.terms.checked) {
                showAuthError(registerForm, 'Agree to the Terms of use and Privacy policy to continue.');
                registerForm.elements.terms.focus();
                return;
            }

            const submitButton = registerForm.querySelector('button[type="submit"]');
            if (submitButton) submitButton.disabled = true;
            try {
                await sendAuthRequest('/api/register', {
                    full_name: fullName,
                    email,
                    password,
                    confirm_password: confirmPassword,
                    terms: registerForm.elements.terms.checked
                });
                window.location.href = 'profile.html';
            } catch (error) {
                const message = error instanceof TypeError
                    ? 'Could not reach the Foodie server. Start it with py server.py.'
                    : error.message;
                showAuthError(registerForm, message || 'Could not create your account. Please try again.');
            } finally {
                if (submitButton) submitButton.disabled = false;
            }
        });
    }

    async function updateSignedInUser() {
        try {
            const response = await fetch('/api/me', { credentials: 'same-origin' });
            if (!response.ok) {
                if (response.status === 401) {
                    const savedList = document.querySelector('#saved-recipes-list');
                    const savedCount = document.querySelector('#saved-recipe-count');
                    if (savedList) {
                        savedList.replaceChildren();
                        const emptyMessage = document.createElement('p');
                        emptyMessage.className = 'saved-recipes-empty';
                        emptyMessage.textContent = 'Sign in to see your saved recipes.';
                        savedList.append(emptyMessage);
                    }
                    if (savedCount) savedCount.textContent = '0';
                }
                return;
            }
            const result = await response.json();
            const user = result.user;
            const savedList = document.querySelector('#saved-recipes-list');
            const savedCount = document.querySelector('#saved-recipe-count');
            if (!user) {
                if (savedList) {
                    savedList.replaceChildren();
                    const emptyMessage = document.createElement('p');
                    emptyMessage.className = 'saved-recipes-empty';
                    emptyMessage.textContent = 'Sign in to see your saved recipes.';
                    savedList.append(emptyMessage);
                }
                if (savedCount) savedCount.textContent = '0';
                return;
            }

            const profileName = document.querySelector('.profile-info h2');
            const profileContact = document.querySelector('.profile-contact');
            const kitchenLink = document.querySelector('.header-actions .login');
            if (profileName) profileName.textContent = user.full_name;
            if (profileContact) profileContact.textContent = user.email;
            if (kitchenLink) {
                kitchenLink.textContent = 'My kitchen';
                const link = kitchenLink.closest('a');
                if (link) link.href = 'profile.html';
            }

            if (savedList) {
                try {
                    const savedResponse = await fetch('/api/me/saved-recipes', { credentials: 'same-origin' });
                    if (!savedResponse.ok) return;
                    const savedResult = await savedResponse.json();
                    if (savedCount) savedCount.textContent = String(savedResult.recipes.length);
                    savedList.replaceChildren();
                    if (!savedResult.recipes.length) {
                        const emptyMessage = document.createElement('p');
                        emptyMessage.className = 'saved-recipes-empty';
                        emptyMessage.textContent = 'You have no saved recipes yet.';
                        savedList.append(emptyMessage);
                    }
                    for (const recipe of savedResult.recipes) {
                        const card = document.createElement('article');
                        card.className = 'comm';
                        const link = document.createElement('a');
                        link.href = `product.html?id=${recipe.id}`;
                        const image = document.createElement('img');
                        image.src = recipe.cover_image || 'img/Pastatwo photo.png';
                        image.alt = recipe.title;
                        const category = document.createElement('div');
                        category.className = 'comm-category';
                        const categoryName = document.createElement('p');
                        categoryName.textContent = (recipe.category_name || 'RECIPE').toUpperCase();
                        const heart = document.createElement('span');
                        heart.setAttribute('aria-hidden', 'true');
                        heart.textContent = '♡';
                        category.append(categoryName, heart);
                        const title = document.createElement('h2');
                        title.textContent = recipe.title;
                        const author = document.createElement('p');
                        author.id = 'author';
                        author.textContent = `By ${recipe.author_name}`;
                        const time = document.createElement('p');
                        time.textContent = `${(recipe.prep_time || 0) + (recipe.cooking_time || 0)} min · ${recipe.difficulty || 'Easy'}`;
                        link.append(image, category, title, author, time);
                        card.append(link);
                        savedList.append(card);
                    }
                } catch (error) {
                    // Keep the profile's sample cards if the API is unavailable.
                }
            }
        } catch (error) {
            // The static pages still render if the local API is not running.
        }
    }

    updateSignedInUser();
    window.addEventListener('pageshow', (event) => {
        if (event.persisted) updateSignedInUser();
    });
}

{
    const profileTabs = document.querySelectorAll('.profile-tabs a');
    for (const tab of profileTabs) {
        tab.addEventListener('click', () => {
            for (const item of profileTabs) item.classList.toggle('active-tab', item === tab);
        });
    }
}

{
    const product = document.querySelector('#product[data-recipe-id]');
    if (product) {
        const recipeId = new URLSearchParams(window.location.search).get('id') || product.dataset.recipeId;
        const feedback = document.querySelector('#recipe-feedback');
        const commentsContainer = document.querySelector('#recipe-comments');
        const postButton = document.querySelector('#post-comment-button');
        const commentInput = document.querySelector('#text');
        const saveButton = document.querySelector('#save-recipe-button');

        function showRecipeFeedback(message, success = false) {
            if (!feedback) return;
            feedback.textContent = message;
            feedback.hidden = !message;
            feedback.classList.toggle('is-success', success);
        }

        async function api(path, options = {}) {
            const response = await fetch(path, {
                credentials: 'same-origin',
                ...options,
                headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers }
            });
            const result = await response.json().catch(() => ({}));
            if (!response.ok) {
                const error = new Error(result.error || 'Could not complete the request.');
                error.status = response.status;
                throw error;
            }
            return result;
        }

        function renderComments(comments) {
            if (!commentsContainer) return;
            commentsContainer.replaceChildren();
            for (const comment of comments) {
                const article = document.createElement('div');
                article.className = 'comment';
                const avatar = document.createElement('img');
                avatar.src = comment.profile_image || 'img/Portrait photo.png';
                avatar.alt = '';
                avatar.className = 'comment-avatar';
                const body = document.createElement('div');
                const meta = document.createElement('p');
                meta.className = 'comment-meta';
                const date = new Date(comment.created_at);
                const days = Math.max(0, Math.floor((Date.now() - date.getTime()) / 86400000));
                const timeLabel = !Number.isFinite(date.getTime()) ? '' : days === 0 ? 'Today' : days === 1 ? '1 day ago' : `${days} days ago`;
                meta.textContent = `${comment.full_name} · ${timeLabel}`;
                const text = document.createElement('p');
                text.className = 'comment-text';
                text.textContent = comment.content;
                body.append(meta, text);
                article.append(avatar, body);
                commentsContainer.append(article);
            }
        }

        async function loadComments() {
            try {
                const result = await api(`/api/recipes/${recipeId}/comments`);
                renderComments(result.comments || []);
            } catch (error) {
                // Keep the sample comment visible when opened without the local server.
            }
        }

        async function loadRecipe() {
            try {
                const result = await api(`/api/recipes/${recipeId}`);
                const recipe = result.recipe;
                const title = document.querySelector('#recipe-title');
                const breadcrumb = document.querySelector('#recipe-breadcrumb-title');
                const description = document.querySelector('#creamy');
                const author = document.querySelector('#recipe-author-name');
                const cover = document.querySelector('#recipe-cover');
                if (title) title.textContent = recipe.title;
                if (breadcrumb) breadcrumb.textContent = ` ${recipe.title}`;
                if (description) description.textContent = recipe.description || '';
                if (author) author.textContent = recipe.author_name;
                if (cover && recipe.cover_image) cover.src = recipe.cover_image;
                const timeValues = document.querySelectorAll('.PRtotaltime .time h2');
                if (timeValues[0]) timeValues[0].textContent = `${(recipe.prep_time || 0) + (recipe.cooking_time || 0)} minutes`;
                if (timeValues[1]) timeValues[1].textContent = `${recipe.prep_time || 0} / ${recipe.cooking_time || 0} min`;
                if (timeValues[2]) timeValues[2].textContent = (recipe.difficulty || 'easy').replace(/^./, letter => letter.toUpperCase());
                if (timeValues[3]) timeValues[3].textContent = `${recipe.servings || 4} people`;

                const ingredients = document.querySelector('#recipe-ingredients');
                if (ingredients && result.ingredients) {
                    ingredients.replaceChildren();
                    for (const ingredient of result.ingredients) {
                        const label = document.createElement('label');
                        const checkbox = document.createElement('input');
                        checkbox.type = 'checkbox';
                        label.append(checkbox, document.createTextNode(` ${[ingredient.amount, ingredient.name].filter(Boolean).join(' ')}`));
                        ingredients.append(label);
                    }
                }
                const instructions = document.querySelector('#recipe-instructions');
                if (instructions && result.instructions) {
                    const heading = instructions.querySelector('h2');
                    instructions.replaceChildren();
                    if (heading) instructions.append(heading);
                    for (const step of result.instructions) {
                        const [stepTitle, ...descriptionParts] = step.description.split('|');
                        const article = document.createElement('article');
                        article.className = 'recipe-step';
                        const number = document.createElement('span');
                        number.textContent = String(step.step_number).padStart(2, '0');
                        const content = document.createElement('div');
                        const heading = document.createElement('h3');
                        heading.textContent = stepTitle;
                        const paragraph = document.createElement('p');
                        paragraph.textContent = descriptionParts.join('|');
                        content.append(heading, paragraph);
                        article.append(number, content);
                        instructions.append(article);
                    }
                }
                if (saveButton) {
                    saveButton.dataset.saved = String(result.saved);
                    saveButton.setAttribute('aria-pressed', String(result.saved));
                    saveButton.textContent = result.saved ? '✓ Saved recipe' : '♡  Save recipe';
                }
            } catch (error) {
                if (error instanceof TypeError) showRecipeFeedback('Start the local site server with py server.py to enable recipe actions.');
            }
        }

        if (saveButton) saveButton.addEventListener('click', async () => {
            const nextSaved = saveButton.dataset.saved !== 'true';
            saveButton.disabled = true;
            try {
                const result = await api(`/api/recipes/${recipeId}/save`, { method: 'POST', body: JSON.stringify({ saved: nextSaved }) });
                saveButton.dataset.saved = String(result.saved);
                saveButton.setAttribute('aria-pressed', String(result.saved));
                saveButton.textContent = result.saved ? '✓ Saved recipe' : '♡  Save recipe';
                showRecipeFeedback(result.saved ? 'Recipe saved to your kitchen.' : 'Recipe removed from your saved list.', true);
            } catch (error) {
                if (error.status === 401) window.location.href = 'login.html?next=product.html';
                else showRecipeFeedback(error.message || 'Could not save this recipe.');
            } finally {
                saveButton.disabled = false;
            }
        });

        const shareButton = document.querySelector('#share-recipe-button');
        if (shareButton) shareButton.addEventListener('click', async () => {
            try {
                if (navigator.share) await navigator.share({ title: document.title, url: location.href });
                else if (navigator.clipboard) {
                    await navigator.clipboard.writeText(location.href);
                    showRecipeFeedback('Recipe link copied.', true);
                } else showRecipeFeedback(`Copy this recipe link: ${location.href}`);
            } catch (error) {
                if (error.name !== 'AbortError') showRecipeFeedback('Could not share the recipe link.');
            }
        });

        if (postButton && commentInput) postButton.addEventListener('click', async () => {
            const content = commentInput.value.trim();
            if (!content) {
                showRecipeFeedback('Write a comment before posting.');
                commentInput.focus();
                return;
            }
            postButton.disabled = true;
            try {
                await api(`/api/recipes/${recipeId}/comments`, { method: 'POST', body: JSON.stringify({ content }) });
                commentInput.value = '';
                showRecipeFeedback('Your comment was posted.', true);
                await loadComments();
            } catch (error) {
                if (error.status === 401) window.location.href = 'login.html?next=product.html';
                else showRecipeFeedback(error.message || 'Could not post the comment.');
            } finally {
                postButton.disabled = false;
            }
        });

        loadRecipe();
        loadComments();
    }
}
