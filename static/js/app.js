document.addEventListener('DOMContentLoaded', function () {
    const forms = document.querySelectorAll('form');
    forms.forEach(function (form) {
        form.addEventListener('submit', function () {
            const buttons = form.querySelectorAll('button[type="submit"], input[type="submit"]');
            buttons.forEach(function (button) {
                button.disabled = true;
                button.classList.add('button-disabled');
            });
        });
    });

    const alerts = document.querySelectorAll('.flash-message');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            alert.classList.add('fade-out');
            setTimeout(function () {
                alert.remove();
            }, 500);
        }, 5000);
    });

    const copyButtons = document.querySelectorAll('[data-copy-target]');
    copyButtons.forEach(function (button) {
        button.addEventListener('click', function () {
            const targetId = button.getAttribute('data-copy-target');
            const target = document.getElementById(targetId);
            if (target) {
                navigator.clipboard.writeText(target.textContent.trim()).then(function () {
                    button.textContent = 'Copied!';
                    setTimeout(function () {
                        button.textContent = 'Copy';
                    }, 1500);
                });
            }
        });
    });
});