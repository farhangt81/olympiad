(function() {

    const $ = django.jQuery;

    $(document).ready(function(){

        const olympiad = $("#id_olympiad");
        const teacher = $("#id_teacher");

        teacher.select2({
            ajax: {
                delay: 250,
                data: function(params) {
                    return {
                        term: params.term,
                        olympiad: olympiad.val()
                    };
                }
            }
        });

    });

})();
