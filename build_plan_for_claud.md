# Build plan input for claude
Here is the changes I want to make to backlinks. In all cases, confirm each steps before you execute them, keep each function tight and pythonic.

if I have a number period space name colon, Im defining a function. For example (1. this_is_a_function:) I'm telling you I want a function called this_is_a_function and then everything after the colon is what I want it to do.
# A new folder(Subpackage) called sql contains classes and functions to read and write from an SQLight database.
I want a class that does the following.
1. takes an input SQLLIGHT_DB_PATH (can be absolute or releative), and checks to see if there is an sqllight database.
If it's there, users it. If not, it will create a new sqlight database in that location
It will check checks if the below three tables exists, if they don't. it will create the three tables
2. read: has a function to read from the tables
    * Takes as input table name, the name of the column used to identify records, and the records to look up using the column name defined before, additonal logic
    * if the record is blank, just reads in the whole table.
    * if the records use used to pull the records is a list, it pulls multiple records
    * if addtional logic is provided, it will apply that lgoic
3. write: writes to a table Takes as input a table name, a way to idenfitiy a record, and what data needs to be written
4. delete: Has a function to delete a record. takes as input a table name, a way to identify the record,
5. update: Has a method to update a record
    * uses 3 and 4, will first delete the record then insert the new record. If the record doesn't exists, will just append it.
6. init_db: And function that initlizes the database
7. read_config: A function the reads everything into a dict from the config table and returns it as a dict

I want the a sqllight database to contain the following three tables
1. A table called md_tracker. This table will holds a list off all files,
   * markdown_id - varchar(32) - the id of a markdown file listed in the yaml of the markdown files
   * filepath - varchar(512) truncted filepath of each markdown file starting at ROOT_PATH,
   * title - varchar(128) - title listed in the markdown yaml portion
   * creation_datetime - date the markdown file was created (in the yaml header)
   * update_datetime - the date the markdown file was last updated
   * tags - varchar(256) - the list of tags that are in each yaml header of the markdown files
   * id - varchar(32) - a md5(id||filepath)
   * links_nbr - int - number of links contained in the markdown file
   * backlinks_nbr - int - number of back links contained in each markdown file
2. table called linkage. Another table that holds the output of all generated crosslinks linkage.py
    * source_id - varchar(32) - id of the markdown file (matches the id from md_tracker). This is the markdown file the contains a link (not in the backlinks section)
    * source_to_target_link - varchar(512) - the link to the the target markdown file, is relative based on ROOT_PATH.
    * target_id - varchar(32) - id of the markdown file, _if it exists!_  (matches the id from md_tracker)
    * status - varchar(32) - if the source_to_target_link is valid (ie, it actually points to markdown file) then shows 'valid', if the link starts with 'http' then 'outside', else 'broken'
    * backlink - bool - indicator if the target_id has a link in the backlinks section of the markdown document that points back to the source_id and is valid
    * update_date - datetime - time the record was updated
3. A third table called config. This tables contains the configurations of the systems.
    * key - text- the confiuration name
    * value - text - the value of the configuration

# Another folder(Subpackage) called markdown that can do the following
The following constants are defined:
MARKDOWN_LINK_REGEX = r"\[([^\]]*)\]\(([^)]*\.md)\)"
LINK_REGEX = r"\[([^\]]+)\]\(([^)]+)\)"
MARKDOWN_HEADER_FINDERR = r"title:.*"
BACKLINKS_REGEX = r"# Backlinks\n"
BACKLINKS_SECTION = BACKLINKS_REGEX + r"(.*?)(?=\n# |\Z)"
BACKLINKS_HEADER = "\n" + BACKLINKS_REGEX + "\n\n"
DOCUMENT_FIELDS = {
    "PATH": empty_path(),
    "REL_PATH": "",
    "BACKLINKS": {},
    "BACKLINKS_PATH": [],
    "LINKS": {},
    "LINKS_PATH": [],
    "NEED2UPDATE": False,
    "CONTENT": "",
    "YAML":  {}
}


I want a file called markdown.py that has the following
has a dataclass called page with the fields as defined by DOCUMENT_FIELDS. When page is initated, it needs an absolute path. It will then read in a markdown file using read_markdown (see below) and popualte all of the fields defined by document. it will then invoke in order relative_maker, get_yaml, split_backlinks, link_finder, and backlink_finder

1. read_markdown: reads the CONTENT of markdown
  * all the CONTENT read in will be stored in CONTENT.
2. relative_maker: that takes the PATH and makes it relative to ROOT_PATH and stores the value as REL_PATH.
3. write_markdown: takes a text input, and will write that to the that specified in PATH
4. get_yaml: will invove yaml.pull_yaml and populate YAML.
3. split_backlinks: that looks at CONTENT, and then returns a tuple of two where the first portion is everything before BACKLINKS_REGEX and the second thing is everything after the BACKLINKS_REGEX.
4. populate_links: invokes link_finder, but passes in content. it will take the output and populate LNKS (will fully overwrite and value there). it will then take all the keys, make them unique, create them as a list and populate (overwrite anyhting already there) LINKS_PATH
4. link_finder: takes a text input and can find all links using LINK_REGEX and returns a dictionary , with the key being the path of the key, and the value being the title the part inside the [ ].
5. link_add: takes a path, a header, and a backlink bool. it will adds it as a key value pair to LINKS (BACKLINKS if backlink is true), and append the value to LINKS_PATH (backlinks_path if backlinks is true) will use FORMAT_REL_PATH from random.stuff to ensure the path is relative. sets NEED2UPDATE to True
6. link_del: takes a key, and backlink bool. It will delete the key-value pair from LINKS (BACKLINKS if backlink is true) and the value matching the key in LINKS_PATH (BACKLINKS_PATH is backlinks is true). sets NEED2UPDATE to True
5. backlink_finder: takes text input, invokes link_finder and passes in it's text input. it will take the dicitonary output and store it in BACKLINKS (overwrite), it will take the keys, unique them, put them in a list and store them as BACKLINKS_PATH.
7. create_backlink_section: takes BACKLINKS, and creates a list of strings such that the they are set as [value](key), sorted by value. It will then store this list in alphabetical order, and merge the string together, each one a new line and starting with "* ". Then it will prepend "# Backlinks \n". if BACKLINKS is an empty dictionary, will just produce a blank string.
8. save_markdown: calles yaml.dick_to_yaml, appends CONTENT to it, and then appends the output of create_backlink_section all into one text string. it will then called write_markdown and save it to the location set in PATH.


# another filder called yaml with a _)
The following constanst are defined:

META_FIELDS = [
    "id",
    "title",
    "description",
    "published",
    "date",
    "tages",
    "editor",
    "datecreated"",
    "backlink",
    "lock":
]

I want a file that does the following.
1. yaml_splitter: It takes as input text, and splits the text into the yaml portion and everything. The yaml portions is identified by the text starting with '---' and ends with '---', it returns the yaml portion adn everything else as tuple of 2
2. yalm_to_dict: it takes the yaml portion (from above) and converts it a key value pair. It does this by first looping through a list called YAML_FIELDS and see if the values are in there. If there are still addtional values inthe yalm, it will just add as a key-value pair. It will return a dict. if it doesn't find the following keys:
    * id: md5 hash of the current system datetime
    * lock: set to False
    * backlink: set to true
3. dict_to_yaml: It will take a dict and conver it to a text that starts with "---" has a new line for each key value pair, with the format as key: value. then ends in '---'. It does it in order of the META_FIELDS, and then any addtional fields still in the dictionary are added at the end but before the '---'. it returns a text
4. pull_yaml. Will take a string as input and then invoke, in order yaml_splitter, takes only the first output, and passes that to yalm_to_dict, and then returns that output.

