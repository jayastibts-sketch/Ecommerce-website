// static/js/script.js

// Main initialization when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    initializeCartFunctionality();
    initializePaymentMethodToggle();
    initializeFormValidations();
    initializeDeleteConfirmations();
    initializeQuantityInputs();
});

// Cart functionality
function initializeCartFunctionality() {
    // Cart quantity validation and update
    const cartForms = document.querySelectorAll('form[action*="update_cart"]');
    cartForms.forEach(form => {
        form.addEventListener('submit', function(e) {
            const input = this.querySelector('input[type="number"]');
            if (input && input.value < 1) {
                e.preventDefault();
                alert('Quantity must be at least 1');
                input.value = 1;
            }
        });
    });
}

// Payment method toggle functionality
function initializePaymentMethodToggle() {
    const paymentMethods = document.querySelectorAll('input[name="payment_method"]');
    const creditCardDetails = document.getElementById('creditCardDetails');
    
    function toggleCreditCardFields() {
        const selectedMethod = document.querySelector('input[name="payment_method"]:checked');
        if (selectedMethod && selectedMethod.value === 'Credit Card') {
            creditCardDetails.style.display = 'block';
        } else {
            creditCardDetails.style.display = 'none';
        }
    }
    
    if (paymentMethods.length > 0 && creditCardDetails) {
        paymentMethods.forEach(method => {
            method.addEventListener('change', toggleCreditCardFields);
        });
        
        toggleCreditCardFields(); // Initial call
    }
}

// Form validation
function initializeFormValidations() {
    // Category form validation
    const categoryForm = document.querySelector('form[action*="category"]');
    if (categoryForm) {
        categoryForm.addEventListener('submit', function(e) {
            const nameInput = document.getElementById('name');
            if (nameInput && !nameInput.value.trim()) {
                e.preventDefault();
                alert('Category name is required!');
                nameInput.focus();
            }
        });
    }

    // Product form validation
    const productForm = document.querySelector('form[action*="product"]');
    if (productForm) {
        productForm.addEventListener('submit', function(e) {
            let isValid = true;
            const nameInput = document.getElementById('name');
            const priceInput = document.getElementById('price');
            const stockInput = document.getElementById('stock');
            
            if (nameInput && !nameInput.value.trim()) {
                alert('Product name is required!');
                nameInput.focus();
                isValid = false;
            }
            
            if (priceInput && (!priceInput.value || parseFloat(priceInput.value) <= 0)) {
                alert('Product price must be greater than 0!');
                priceInput.focus();
                isValid = false;
            }
            
            if (stockInput && (!stockInput.value || parseInt(stockInput.value) < 0)) {
                alert('Product stock cannot be negative!');
                stockInput.focus();
                isValid = false;
            }
            
            if (!isValid) {
                e.preventDefault();
            }
        });
    }

    // Checkout form validation
    const checkoutForm = document.querySelector('form[action*="checkout"]');
    if (checkoutForm) {
        checkoutForm.addEventListener('submit', function(e) {
            let isValid = true;
            const nameInput = document.getElementById('name');
            const emailInput = document.getElementById('email');
            const addressInput = document.getElementById('address');
            
            if (nameInput && !nameInput.value.trim()) {
                alert('Full name is required!');
                nameInput.focus();
                isValid = false;
            }
            
            if (emailInput && !isValidEmail(emailInput.value)) {
                alert('Please enter a valid email address!');
                emailInput.focus();
                isValid = false;
            }
            
            if (addressInput && !addressInput.value.trim()) {
                alert('Shipping address is required!');
                addressInput.focus();
                isValid = false;
            }
            
            if (!isValid) {
                e.preventDefault();
            }
        });
    }
}

// Delete confirmation dialogs
function initializeDeleteConfirmations() {
    const deleteButtons = document.querySelectorAll('a[href*="delete"]');
    deleteButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            const message = 'Are you sure you want to delete this item?';
            if (!confirm(message)) {
                e.preventDefault();
            }
        });
    });
}

// Quantity input controls
function initializeQuantityInputs() {
    const quantityInputs = document.querySelectorAll('input[name^="quantity"]');
    quantityInputs.forEach(input => {
        // Ensure value is at least 1
        input.addEventListener('change', function() {
            if (this.value < 1) {
                this.value = 1;
            }
            
            // Check if exceeds stock if data-max is set
            const maxStock = this.getAttribute('data-max');
            if (maxStock && this.value > maxStock) {
                this.value = maxStock;
                alert(`Only ${maxStock} items available in stock`);
            }
        });
    });
}

// Utility functions for validation
function isValidEmail(email) {
    const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return re.test(email);
}