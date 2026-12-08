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