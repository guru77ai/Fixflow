/* ============================================================
   FixFlow frontend runtime (Fomantic pilot)
   - Idempotent Fomantic initialization (initial + HTMX content)
   - Theme persistence (light/dark/system) without FOUC
   - HTMX lifecycle handling (loading states, cleanup)
   - Single jQuery instance, delegated listeners only
   ============================================================ */
(function () {
    'use strict';

    var FIXFLOW = (window.FixFlow = window.FixFlow || {});

    /* ---------------- Theme ---------------- */
    FIXFLOW.theme = {
        KEY: 'fixflow-theme',
        get: function () {
            return localStorage.getItem(this.KEY) || 'system';
        },
        apply: function (value) {
            var root = document.documentElement;
            var dark = value === 'dark' ||
                (value === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
            root.setAttribute('data-theme', dark ? 'dark' : 'light');
        },
        set: function (value) {
            localStorage.setItem(this.KEY, value);
            this.apply(value);
            document.dispatchEvent(new CustomEvent('fixflow:theme-changed', { detail: { theme: value } }));
        },
        resolved: function () {
            var value = this.get();
            var dark = value === 'dark' ||
                (value === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
            return dark ? 'dark' : 'light';
        }
    };
    FIXFLOW.theme.apply(FIXFLOW.theme.get());

    /* ---------------- Idempotent Fomantic init ---------------- */
    FIXFLOW.init = function (root) {
        var $root = root ? $(root) : $(document);
        var $scope = $root.is('body') ? $(document) : $root;

        $scope.find('.ui.dropdown').each(function () {
            var $el = $(this);
            if ($el.data('module-dropdown')) { return; }
            $el.dropdown({ allowCategorySelection: false });
        });
        $scope.find('.ui.accordion').each(function () {
            var $el = $(this);
            if ($el.data('module-accordion')) { return; }
            $el.accordion();
        });
        $scope.find('.ui.checkbox').each(function () {
            var $el = $(this);
            if ($el.data('module-checkbox')) { return; }
            $el.checkbox();
        });

        FIXFLOW.bindLegacyBehaviors($scope);
    };

    /* ---------------- Legacy behavior adapters ----------------
       Converted templates keep their original DOM shape but carry
       data-ff-* attributes instead of Bootstrap's data-bs-* plugin
       attributes. These adapters provide the interactions. */
    FIXFLOW.bindLegacyBehaviors = function ($scope) {
        var $root = $scope && $scope.length ? $scope : $(document);

        // Menus: [data-ff="dropdown"] toggles the adjacent .ff-menu
        $root.find('[data-ff="dropdown"]').not('[data-ff-bound]').each(function () {
            var $trigger = $(this);
            $trigger.attr('data-ff-bound', '1');
            $trigger.attr('aria-haspopup', 'true').attr('aria-expanded', 'false');
            $trigger.on('click.ffmenu', function (event) {
                event.preventDefault();
                event.stopPropagation();
                var $menu = $trigger.parent().children('.ff-menu').first();
                if (!$menu.length) { return; }
                var willOpen = !$menu.hasClass('ff-open');
                $('.ff-menu').removeClass('ff-open');
                $('[data-ff="dropdown"]').attr('aria-expanded', 'false');
                if (willOpen) {
                    $menu.addClass('ff-open');
                    $trigger.attr('aria-expanded', 'true');
                }
            });
        });

        // Modals: [data-ff="modal"] opens the Fomantic modal in data-ff-target
        $root.find('[data-ff="modal"]').not('[data-ff-bound]').each(function () {
            var $trigger = $(this);
            $trigger.attr('data-ff-bound', '1');
            $trigger.on('click.ffmodal', function (event) {
                event.preventDefault();
                var target = $trigger.attr('data-ff-target');
                if (target) { $(target).modal('show'); }
            });
        });

        // Tabs: [data-ff="tab"] toggles panes referenced by data-ff-target
        $root.find('[data-ff="tab"]').not('[data-ff-bound]').each(function () {
            var $trigger = $(this);
            $trigger.attr('data-ff-bound', '1');
            $trigger.attr('role', 'tab');
            $trigger.on('click.fftabs', function (event) {
                event.preventDefault();
                var target = $trigger.attr('data-ff-target');
                if (!target) { return; }
                $trigger.closest('.ff-tabs').find('.ff-tab-link').removeClass('active');
                $trigger.addClass('active');
                $('.ff-tab-pane').removeClass('active');
                $(target).addClass('active');
            });
        });

        // Dismissals: [data-ff-dismiss="modal"] closes the enclosing modal
        $root.find('[data-ff-dismiss="modal"]').not('[data-ff-bound]').each(function () {
            var $el = $(this);
            $el.attr('data-ff-bound', '1');
            $el.on('click.ffdismiss', function (event) {
                event.preventDefault();
                $el.closest('.ui.modal').modal('hide');
            });
        });
    };

    // One delegated document-level close for open menus
    $(document).on('click.ffmenuclose', function () {
        $('.ff-menu.ff-open').removeClass('ff-open');
        $('[data-ff="dropdown"]').attr('aria-expanded', 'false');
    });

    /* ---------------- Confirmation modal ----------------
       Usage: form[data-confirm] is intercepted on submit and a themed
       Fomantic modal asks for confirmation before proceeding. */
    FIXFLOW.bindConfirms = function (root) {
        $(root || document).find('form[data-confirm]').not('[data-confirm-bound]').each(function () {
            var $form = $(this);
            $form.attr('data-confirm-bound', '1');
            $form.on('submit.ffconfirm', function (event) {
                if ($form.data('confirmed')) { return; }
                event.preventDefault();
                FIXFLOW.confirm({
                    message: $form.attr('data-confirm'),
                    onApprove: function () {
                        $form.data('confirmed', true);
                        $form.trigger('submit');
                    }
                });
            });
        });
    };

    FIXFLOW.confirm = function (options) {
        var settings = typeof options === 'string' ? { message: options } : (options || {});
        var $modal = $('#ff-confirm-modal');
        if (!$modal.length) { return; }
        $modal.find('.ff-confirm-message').text(settings.message || '');
        var onApprove = settings.onApprove || function () {};
        $modal.modal({
            closable: false,
            transition: 'scale',
            onApprove: function () { onApprove(); }
        }).modal('show');
    };

    /* ---------------- HTMX loading state ---------------- */
    document.body.addEventListener('htmx:beforeRequest', function (event) {
        var source = event.detail.elt;
        var target = document.querySelector(source.getAttribute('hx-target') || '');
        if (target) { target.classList.add('ff-htmx-loading'); }
    });
    document.body.addEventListener('htmx:afterSwap', function (event) {
        var source = event.detail.elt;
        var target = document.querySelector(source.getAttribute('hx-target') || '');
        if (target) { target.classList.remove('ff-htmx-loading'); }
        FIXFLOW.init(event.detail.target || document.body);
    });
    document.body.addEventListener('htmx:afterSettle', function (event) {
        FIXFLOW.init(event.detail.target || document.body);
        FIXFLOW.bindConfirms(event.detail.target || document.body);
    });
    document.body.addEventListener('htmx:responseError', function () {
        if (window.jQuery) {
            $.toast({
                class: 'error',
                title: window.gettext ? gettext('Request failed') : 'Request failed',
                message: window.gettext ? gettext('An unexpected error occurred. Please try again.') : 'An unexpected error occurred. Please try again.',
                displayTime: 4500
            });
        }
    });

    /* ---------------- DOM ready ---------------- */
    $(function () {
        FIXFLOW.init(document.body);
        FIXFLOW.bindConfirms(document.body);

        $('#ff-sidebar-toggle').on('click', function () {
            document.body.classList.toggle('ff-sidebar-open');
        });
        $('.ff-backdrop').on('click', function () {
            document.body.classList.remove('ff-sidebar-open');
        });
        $('#ff-theme-toggle').on('click', function () {
            var current = FIXFLOW.theme.resolved();
            FIXFLOW.theme.set(current === 'dark' ? 'light' : 'dark');
        });
        $(document).on('click', '[data-set-theme]', function () {
            FIXFLOW.theme.set($(this).data('set-theme'));
        });
    });
})();
