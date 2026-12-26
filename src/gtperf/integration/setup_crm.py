"""Send the setup files in salesforce/ to the practice org.

python -m gtperf.integration.setup_crm          tests the files, saves nothing
python -m gtperf.integration.setup_crm deploy   tests them, then saves them

It stops in a production org. If one part fails, Salesforce saves no part at all.
"""

import io
import sys
import time
import zipfile

from simple_salesforce import Salesforce
from simple_salesforce.exceptions import SalesforceMalformedRequest

from gtperf.config import PROJECT_ROOT
from gtperf.integration.crm import start_crm

FOLDER = PROJECT_ROOT / "salesforce"
# An object that has one of these fields was saved before, so its records have numbers.
SAVED_BEFORE = {"Enterprise_ID__c", "Reference_Key__c", "Requirement_Key__c"}
NUMBER = "<type>AutoNumber</type>"
# Sent only while a number field is new: number the records already there, from 1. Sent
# again later, it could restart the numbering.
FIRST_TIME = "<populateExistingRows>true</populateExistingRows><startingNumber>1</startingNumber>"
# Words that Salesforce puts in the address of an org that is not in production.
PRACTICE = ["develop", "sandbox", "scratch", "trailblaze"]
FINISHED = ["Succeeded", "SucceededPartial", "Failed", "Canceled"]


def without_number(crm: Salesforce) -> set[str]:
    """The objects that have no number field in the org yet.

    It asks for the definitions, because describe() leaves out fields that this user may
    not see, and a new field starts hidden.
    """
    new = set()
    for path in (FOLDER / "objects").glob("*.object"):
        query = (
            "SELECT QualifiedApiName FROM FieldDefinition "
            f"WHERE EntityDefinition.QualifiedApiName = '{path.stem}'"
        )
        found = crm.toolingexecute("query/", params={"q": query})["records"]
        if not SAVED_BEFORE & {field["QualifiedApiName"] for field in found}:
            new.add(path.stem)
    return new


def pack(new: set[str] = frozenset()) -> io.BytesIO:
    """All setup files in one zip, with the package list at the top."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(FOLDER.rglob("*")):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                if path.suffix == ".object" and path.stem in new:
                    text = text.replace(NUMBER, FIRST_TIME + NUMBER)
                archive.writestr(path.relative_to(FOLDER).as_posix(), text)
    return packed


def stop_in_production(crm: Salesforce) -> None:
    """Only a free Developer Edition org or a sandbox may be changed.

    The integration user may not read the type of the org. Then the address decides:
    Salesforce never puts one of the PRACTICE words in the address of a production org.
    """
    query = "SELECT OrganizationType, IsSandbox FROM Organization"
    try:
        org = crm.query(query)["records"][0]
        practice = org["OrganizationType"] == "Developer Edition" or org["IsSandbox"]
    except SalesforceMalformedRequest as error:
        if "INVALID_TYPE" not in str(error.content):
            raise
        _, _, domain = crm.sf_instance.partition(".")
        practice = domain in {f"{word}.my.salesforce.com" for word in PRACTICE}
    if not practice:
        raise RuntimeError("This may be a production org. Nothing was sent.")


def send_setup(crm: Salesforce, save: bool, wait: float = 2, tries: int = 60) -> dict:
    """Send the files and wait for the answer. Without save, Salesforce only tests.

    The switches are lower-case text because Salesforce expects "true", and the client
    library would write Python's "True". With sandbox=True the library keeps them.
    """
    switches = {
        "checkOnly": "false" if save else "true",
        "rollbackOnError": "true",
        "allowMissingFiles": "false",
        "autoUpdatePackage": "false",
        "ignoreWarnings": "false",
        "performRetrieve": "false",
        "purgeOnDelete": "false",
    }
    number = crm.deploy(pack(without_number(crm)), sandbox=True, **switches)["asyncId"]
    for _ in range(tries):
        status = crm.checkDeployStatus(number)
        if status["state"] in FINISHED:
            return status
        time.sleep(wait)
    raise TimeoutError("No answer yet. See Setup > Deployment Status in Salesforce.")


def describe(status: dict) -> str:
    """The result in a few lines: how many parts passed, and each error."""
    detail = status["deployment_detail"]
    lines = [
        (
            f"{status['state']}: {detail['deployed_count']} of {detail['total_count']} "
            f"parts passed, {detail['failed_count']} failed"
        )
    ]
    lines += [f"- {e['file']}: {e['message']}" for e in detail["errors"]]
    return "\n".join(lines)


def main(words: list[str]) -> None:
    """Test the files, and save them only when the test succeeded."""
    crm = start_crm()
    stop_in_production(crm)
    test = send_setup(crm, save=False)
    print("Test, nothing saved.", describe(test))
    if test["state"] != "Succeeded":
        sys.exit("The test did not succeed. Nothing was saved.")
    if words == ["deploy"]:
        saved = send_setup(crm, save=True)
        print("Answer to saving:", describe(saved))
        if saved["state"] != "Succeeded":
            sys.exit("Salesforce did not save the setup.")


if __name__ == "__main__":
    main(sys.argv[1:])
