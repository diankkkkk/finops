// static/js/scripts.js

// Add form submission handling for approval and comparison pages
document.addEventListener('DOMContentLoaded', function() {
    const approvalForm = document.querySelector('#approvalForm');
    const comparisonForm = document.querySelector('#comparisonForm');
    
    // Handle approval form
    if (approvalForm) {
        approvalForm.addEventListener('submit', handleFormSubmit);
    }
    
    // Handle comparison form
    if (comparisonForm) {
        comparisonForm.addEventListener('submit', handleFormSubmit);
    }
});

// Generic form submission handler
async function handleFormSubmit(e) {
    e.preventDefault();
    console.log('Form submitted'); // Debug log
    
    const form = e.target;
    const formData = new FormData(form);
    
    try {
        const response = await fetch(form.action, {
            method: 'POST',
            body: formData,
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            // Get the table body
            const tbody = document.querySelector('.table tbody');
            
            // Create new row
            const newRow = document.createElement('tr');
            
            // Generate status badge HTML
            let statusBadgeHTML = '';
            switch(data.entry.action) {
                case 'Approved':
                    statusBadgeHTML = `
                        <span class="status-badge status-approved">
                            <i class="fas fa-check-circle"></i>
                            Approved
                        </span>
                    `;
                    break;
                case 'Rejected':
                    statusBadgeHTML = `
                        <span class="status-badge status-rejected">
                            <i class="fas fa-times-circle"></i>
                            Rejected
                        </span>
                    `;
                    break;
                default:
                    statusBadgeHTML = `
                        <span class="status-badge status-review">
                            <i class="fas fa-search"></i>
                            Further Investigation
                        </span>
                    `;
            }
            
            // Set row content based on page type
            if (window.location.pathname === '/comparison') {
                newRow.innerHTML = `
                    <td>${data.entry.date}</td>
                    <td>${data.entry.user_name}</td>
                    <td>${data.entry.car_model}</td>
                    <td class="text-center">${statusBadgeHTML}</td>
                    <td>${data.entry.comments || '-'}</td>
                `;
            } else {
                newRow.innerHTML = `
                    <td>${data.entry.date}</td>
                    <td>${data.entry.user_name}</td>
                    <td class="text-center">${statusBadgeHTML}</td>
                    <td>${data.entry.comments || '-'}</td>
                `;
            }
            
            // Add new row to top of table
            tbody.insertBefore(newRow, tbody.firstChild);
            
            // Reset form
            form.reset();
            
            // Show success message
            const toast = document.createElement('div');
            toast.className = 'toast-container position-fixed bottom-0 end-0 p-3';
            toast.innerHTML = `
                <div class="toast show bg-success text-white">
                    <div class="toast-body">
                        <i class="fas fa-check-circle me-2"></i>
                        Review submitted successfully
                    </div>
                </div>
            `;
            document.body.appendChild(toast);
            
            // Remove toast after 3 seconds
            setTimeout(() => toast.remove(), 3000);
        }
    } catch (error) {
        console.error('Error:', error);
        const toast = document.createElement('div');
        toast.className = 'toast-container position-fixed bottom-0 end-0 p-3';
        toast.innerHTML = `
            <div class="toast show bg-danger text-white">
                <div class="toast-body">
                    <i class="fas fa-exclamation-circle me-2"></i>
                    Failed to submit review. Please try again.
                </div>
            </div>
        `;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 3000);
    }
}

// Toast message helper
function showToast(message, type = 'success') {
    const toast = document.createElement('div');
    toast.className = 'toast-container position-fixed bottom-0 end-0 p-3';
    toast.innerHTML = `
        <div class="toast show bg-${type === 'success' ? 'success' : 'danger'} text-white">
            <div class="toast-body">
                <i class="fas fa-${type === 'success' ? 'check' : 'exclamation'}-circle me-2"></i>
                ${message}
            </div>
        </div>
    `;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
}

// Removed genie-related submitQuestion function and event listeners