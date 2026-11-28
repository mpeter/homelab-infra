"""ICX compatibility with cli_command's explicit newline argument."""

from ansible_collections.community.network.plugins.cliconf.icx import (
    Cliconf as ICXCliconf,
)


class Cliconf(ICXCliconf):
    def get(
        self,
        command=None,
        prompt=None,
        answer=None,
        sendonly=False,
        output=None,
        check_all=False,
        newline=True,
    ):
        if not command:
            raise ValueError("must provide value of command to execute")
        if output:
            raise ValueError("'output' value %s is not supported for get" % output)

        return self.send_command(
            command=command,
            prompt=prompt,
            answer=answer,
            sendonly=sendonly,
            check_all=check_all,
            newline=newline,
        )
